import os
import tempfile
import random
import logging
import subprocess
import time
import shutil
from pathlib import Path
from PIL import Image

from core.config import Config
from core.state import StateManager
from services.translator import Translator
from services.video_engine import VideoEngine
from services.gemini import GeminiService
from services.instagram import InstagramService
from services.telegram import TelegramClient
from utils.media_utils import create_masterpiece_cover, build_full_srt, merge_and_split_segments, create_carousel_images

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger(__name__)

def build_partial_srt(segments, part_start, part_end, output_path):
    with open(output_path, "w", encoding="utf-8") as f:
        idx = 1
        for seg in segments:
            if seg["end"] > part_start and seg["start"] < part_end:
                rel_start = max(0, seg["start"] - part_start)
                rel_end = min(part_end - part_start, seg["end"] - part_start)
                if rel_end > rel_start:
                    f.write(f"{idx}\n{format_time(rel_start)} --> {format_time(rel_end)}\n{seg['text']}\n\n")
                    idx += 1

def format_time(seconds):
    if seconds < 0: seconds = 0
    ms = int((seconds - int(seconds)) * 1000)
    return f"{int(seconds)//3600:02d}:{int(seconds)//60%60:02d}:{int(seconds)%60:02d},{ms:03d}"

class BotOrchestrator:
    def __init__(self):
        self.tmp_dir = Path(tempfile.mkdtemp(prefix="auto_bot_"))
        self.state_manager = StateManager()
        self.video_engine = VideoEngine(self.tmp_dir)
        self.translator = Translator()
        self.gemini = GeminiService()

    def cleanup(self):
        if self.tmp_dir.exists(): 
            shutil.rmtree(self.tmp_dir, ignore_errors=True)

    def run(self):
        log.info("Starting Auto Video Bot...")
        state = self.state_manager.load()

        if Config.BOT_STATUS == "متوقف":
            state["is_paused"] = True
            self.state_manager.save(state)
            log.info("⏸️ وضعیت ربات به 'متوقف' تغییر کرد.")
            return
        elif Config.BOT_STATUS == "فعال":
            state["is_paused"] = False
            self.state_manager.save(state)
            log.info("▶️ وضعیت ربات به 'فعال' تغییر کرد. شروع پردازش...")
            
        if state.get("is_paused", False):
            log.info("⏸️ ربات در حالت توقف است.")
            return

        if Config.CUSTOM_VIDEO_URL:
            log.info(f"Custom video URL provided: {Config.CUSTOM_VIDEO_URL}")
            try:
                res = subprocess.run(["yt-dlp", "--print", "%(id)s|%(title)s|%(duration)s", Config.CUSTOM_VIDEO_URL], capture_output=True, text=True, check=True)
                parts = res.stdout.strip().split("|")
                if len(parts) == 3:
                    state["custom_video"] = {
                        "id": parts[0], "title": parts[1],
                        "duration": float(parts[2]) if parts[2] not in ("NA", "None", "") else 0,
                        "current_part": 1, "total_parts": 0, "source_duration": 0
                    }
                    self.state_manager.save(state)
                    log.info(f"✅ Custom video set in state: {parts[1]}")
            except Exception as e:
                log.error(f"Failed to fetch custom video info: {e}")

        is_custom = False
        if state.get("custom_video") and state["custom_video"].get("current_part", 1) <= state["custom_video"].get("total_parts", 1):
            video = state["custom_video"]
            target_part = video.get("current_part", 1)
            existing_total_parts = video.get("total_parts", 0)
            existing_source_duration = video.get("source_duration", 0)
            is_custom = True
            log.info(f"🎯 Processing CUSTOM video: {video['title']}")
        else:
            if is_custom or (state.get("custom_video") and state["custom_video"]["current_part"] > state["custom_video"]["total_parts"]):
                state["custom_video"] = None
                self.state_manager.save(state)

            if Config.VIDEO_INDEX and Config.VIDEO_INDEX.isdigit():
                idx = int(Config.VIDEO_INDEX)
                if idx < len(state["queue"]):
                    state["queue_index"] = idx
                    state["current_part"] = 1
                    state["total_parts"] = 0

            if not state["queue"]:
                try:
                    res = subprocess.run(["yt-dlp", "--flat-playlist", "--playlist-reverse", "--print", "%(id)s|%(title)s|%(duration)s", Config.YOUTUBE_CHANNEL_URL], capture_output=True, text=True, timeout=600, check=True)
                    for line in res.stdout.strip().split("\n"):
                        if "|" in line:
                            p = line.split("|", 2)
                            if len(p) == 3 and p[0]:
                                dur = float(p[2]) if p[2] not in ("NA", "None", "") else 0
                                state["queue"].append({"id": p[0], "title": p[1], "duration": dur})
                except Exception as e:
                    log.error(f"Failed fetching channel videos: {e}")
                    return
                self.state_manager.save(state)

            if state["queue_index"] >= len(state["queue"]): return

            video = state["queue"][state["queue_index"]]
            target_part = state.get("current_part", 1)
            existing_total_parts = state.get("total_parts", 0)
            existing_source_duration = state.get("source_duration", 0)
            log.info(f"📋 Processing QUEUE video (Index {state['queue_index']}): {video['title']}")

        try:
            title_fa = self.translator.translate_text(video["title"])
            
            video_path = self.video_engine.download_video(video["id"])
            eng_segments = self.video_engine.extract_and_transcribe(video_path)
            trans_segments = self.translator.translate_segments(merge_and_split_segments(eng_segments))
            trans_segments = merge_and_split_segments(trans_segments)

            duration = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", video_path], capture_output=True, text=True).stdout.strip())

            remainder = duration % Config.MAX_SEGMENT_DURATION
            if remainder > 0 and remainder <= 20:
                num_parts = int(duration // Config.MAX_SEGMENT_DURATION)
            else:
                num_parts = int(duration // Config.MAX_SEGMENT_DURATION) + (1 if remainder > 0 else 0)
            num_parts = max(1, num_parts)
            
            if is_custom:
                state["custom_video"]["total_parts"] = num_parts
                state["custom_video"]["source_duration"] = round(duration, 1)
            else:
                state["total_parts"] = num_parts
                state["source_duration"] = round(duration, 1)

            best_frame = self.video_engine.get_best_frame(video_path)
            best_intro_frame = best_frame
            best_cover_frame = best_frame

            # 🌟 حالت فقط کروسل
            if Config.PARTS_PER_RUN == 0:
                if Config.CAROUSEL_ENABLED:
                    log.info("🎠 Mode: Carousel Only. Skipping Reels.")
                    full_text = " ".join([s["text"] for s in trans_segments])
                    carousel_data = self.gemini.generate_carousel_data(video["title"], full_text)
                    carousel_paths = create_carousel_images(carousel_data, self.tmp_dir)
                    
                    caption = f"🎬 {title_fa}\n\n{carousel_data['hook_title']}\n\n#انگیزشی #موفقیت #motivation #success #اسکرول"
                    success = InstagramService.upload_carousel(carousel_paths, caption)
                    
                    if success and not Config.DRY_RUN:
                        state["queue_index"] += 1
                        state["current_part"] = 1
                        state["total_parts"] = 0
                        state["source_duration"] = 0
                        self.state_manager.save(state)
                        TelegramClient.send_text("✅ پست کروسل با موفقیت ارسال شد (حالت فقط کروسل).")
                    elif not success:
                        # 🌟 ارسال خطا به تلگرام برای دیباگ
                        TelegramClient.send_text("❌ خطا در آپلود پست کروسل. لطفاً لاگ‌های گیت‌هاب را بررسی کنید.")
                else:
                    log.warning("⚠️ PARTS_PER_RUN is 0 and CAROUSEL_ENABLED is false. Nothing to do.")
                return

            # 🌟 حالت ریلز
            parts_to_process = [p for p in range(target_part, target_part + Config.PARTS_PER_RUN) if p <= num_parts]
            if not parts_to_process: return

            for p_num in parts_to_process:
                if Config.BOT_STATUS == "متوقف": break

                i = p_num - 1
                part_start = i * Config.MAX_SEGMENT_DURATION
                part_end = min((i + 1) * Config.MAX_SEGMENT_DURATION, duration)
                if i > 0: part_start = max(0, part_start - Config.OVERLAP_SECONDS)
                part_len = part_end - part_start
                
                if part_len < 10 and p_num == num_parts:
                    if not Config.DRY_RUN:
                        if is_custom: state["custom_video"]["current_part"] = num_parts + 1
                        else: state["current_part"] = num_parts + 1
                        self.state_manager.save(state)
                    break

                log.info(f"🎬 Processing Part {p_num}/{num_parts}...")
                raw_part_path = str(self.tmp_dir / f"raw_part_{p_num}.mp4")
                part_srt_path = str(self.tmp_dir / f"part_{p_num}.srt")
                processed_part_path = str(self.tmp_dir / f"processed_part_{p_num}.mp4")
                final_path = str(self.tmp_dir / f"final_{p_num}.mp4")
                thumb_path = str(self.tmp_dir / f"thumb_{p_num}.jpg")

                subprocess.run(["ffmpeg", "-y", "-ss", str(part_start), "-i", video_path, "-t", str(part_len), "-c:v", "libx264", "-preset", "veryfast", "-crf", "24", "-threads", "2", "-c:a", "aac", "-b:a", "128k", "-r", "30", "-movflags", "+faststart", raw_part_path], check=True, capture_output=True)

                build_partial_srt(trans_segments, part_start, part_end, part_srt_path)
                self.video_engine.process_part_video(raw_part_path, part_srt_path, processed_part_path)

                part_text = " ".join([s["text"] for s in trans_segments if s["end"] > part_start and s["start"] < part_end])
                gemini_data = self.gemini.generate_light_post_data(video["title"], part_text)
                
                if Config.CUSTOM_CAPTION: final_caption_text = Config.CUSTOM_CAPTION
                else: final_caption_text = f"🎬 {title_fa}\n\n{gemini_data['summary_fa']}"
                    
                if Config.CUSTOM_HASHTAGS: final_hashtags = Config.CUSTOM_HASHTAGS
                else: final_hashtags = f"{Config.FIXED_HASHTAGS_FA} {Config.FIXED_HASHTAGS_EN} {gemini_data['hashtag_fa']}"
                    
                caption = f"{final_caption_text}\n\n{final_hashtags}"

                create_masterpiece_cover(best_cover_frame, gemini_data["cover_title_en"], p_num, num_parts, thumb_path)

                intro_path = str(self.tmp_dir / "intro.mp4")
                if not os.path.exists(intro_path):
                    Image.open(best_intro_frame).convert("RGB").resize((1080, 1920), Image.LANCZOS).save(str(self.tmp_dir / "intro.jpg"), "JPEG")
                    subprocess.run(["ffmpeg", "-y", "-loop", "1", "-i", str(self.tmp_dir / "intro.jpg"), "-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=44100", "-t", "1.0", "-r", "30", "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", intro_path], check=True, capture_output=True)

                concat_file = str(self.tmp_dir / f"concat_{p_num}.txt")
                with open(concat_file, "w", encoding="utf-8") as f: f.write(f"file '{intro_path}'\nfile '{processed_part_path}'\n")

                subprocess.run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", concat_file, "-c:v", "libx264", "-preset", "veryfast", "-crf", "24", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", final_path], check=True, capture_output=True)

                success = InstagramService.upload_reel(final_path, caption, thumb_path, p_num, num_parts)
                
                if success and not Config.DRY_RUN:
                    state["stats"]["success"] += 1
                    if is_custom: state["custom_video"]["current_part"] = p_num + 1
                    else: state["current_part"] = p_num + 1
                    self.state_manager.save(state)
                    TelegramClient.send_text(f"✅ قسمت {p_num} با موفقیت در اینستاگرام پست شد.")
                elif not success and not Config.DRY_RUN:
                    TelegramClient.send_text(f"❌ خطا در پست ریلز قسمت {p_num}.")

                if p_num != parts_to_process[-1]: time.sleep(30)

            # 🌟 اگر ویدیو تموم شد و کروسل فعال بود، کروسل رو بذار
            if state.get("current_part", 1) > state["total_parts"] or (is_custom and state["custom_video"]["current_part"] > state["custom_video"]["total_parts"]):
                if not Config.DRY_RUN:
                    if Config.CAROUSEL_ENABLED:
                        log.info("🎠 Video finished. Generating Carousel...")
                        full_text = " ".join([s["text"] for s in trans_segments])
                        carousel_data = self.gemini.generate_carousel_data(video["title"], full_text)
                        
                        carousel_paths = create_carousel_images(carousel_data, self.tmp_dir)
                        
                        caption = f"🎬 {title_fa}\n\n{carousel_data['hook_title']}\n\n#انگیزشی #موفقیت #motivation #success #اسکرول"
                        success = InstagramService.upload_carousel(carousel_paths, caption)
                        
                        if success:
                            TelegramClient.send_text("✅ پست کروسل پایانی با موفقیت ارسال شد.")
                        else:
                            # 🌟 ارسال خطا به تلگرام
                            TelegramClient.send_text("❌ خطا در آپلود پست کروسل پایانی. لطفاً لاگ‌های گیت‌هاب را بررسی کنید.")

                    if is_custom:
                        state["custom_video"] = None
                    else:
                        state["queue_index"] += 1
                        state["current_part"] = 1
                        state["total_parts"] = 0
                        state["source_duration"] = 0
                    self.state_manager.save(state)

        except Exception as e:
            log.exception("Error in execution:")
            if not Config.DRY_RUN:
                state["stats"]["failed"] += 1
                self.state_manager.save(state)
            TelegramClient.send_error_alert(str(e))

if __name__ == "__main__":
    bot = BotOrchestrator()
    try: bot.run()
    finally: bot.cleanup()