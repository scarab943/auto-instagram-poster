import os, subprocess, shutil, gc
from pathlib import Path
from faster_whisper import WhisperModel
import numpy as np
from core.config import Config
import logging

log = logging.getLogger(__name__)

class VideoEngine:
    def __init__(self, tmp_dir):
        self.tmp_dir = tmp_dir
        log.info(f"Loading Whisper model: {Config.WHISPER_MODEL}")
        self.whisper_model = WhisperModel(Config.WHISPER_MODEL, device="cpu", compute_type="int8")

    def download_video(self, video_id):
        output_tpl = str(self.tmp_dir / f"{video_id}.%(ext)s")
        cookies_path = self.tmp_dir / "cookies.txt"
        
        if Config.YOUTUBE_COOKIES: 
            cookies_path.write_text(Config.YOUTUBE_COOKIES, encoding="utf-8")
            
        base_args = [
            "--proxy", Config.WARP_PROXY, 
            "--no-check-certificates", 
            "--merge-output-format", "mp4", 
            "-o", output_tpl, 
            "--no-warnings", 
            "--retries", "3", 
            "--fragment-retries", "5", 
            "--concurrent-fragments", "4", 
            "--socket-timeout", "30", 
            "--extractor-retries", "3", 
            "--force-ipv4",     
            "--no-cache-dir",   
            # 🌟 ترفند: خود را به عنوان مرورگر واقعی سافاری جا زدن
            "--user-agent", "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.0 Safari/605.1.15",
            # 🌟 استفاده از کلاینت‌های ترکیبی
            "--extractor-args", f"youtube:player_client=ios,android,web_safari;youtubepot-bgutilhttp:base_url={Config.PO_TOKEN_PROVIDER_URL}"
        ]
        
        if shutil.which("deno"): 
            base_args.extend(["--js-runtimes", "deno"])
        elif shutil.which("node"): 
            base_args.extend(["--js-runtimes", "node"])
            
        if cookies_path.exists(): 
            base_args.extend(["--cookies", str(cookies_path)])
        
        # 🌟 اجبار به دانلود فرمت‌های H.264 (avc1) که 403 نمی‌دن
        formats_to_try = [
            "bv*[vcodec^=avc1][ext=mp4]+ba[ext=m4a]/b[ext=mp4]/best",
            "best[ext=mp4]/best",
            "18/22/17/36", 
            "bv*+ba/b", 
            "worst"
        ]
        
        for fmt in formats_to_try:
            cmd = ["yt-dlp", "-f", fmt] + base_args + [f"https://www.youtube.com/watch?v={video_id}"]
            try:
                log.info(f"Trying to download with format: {fmt}...")
                r = subprocess.run(cmd, capture_output=True, text=True, timeout=900)
                
                if r.returncode == 0:
                    for f in self.tmp_dir.glob(f"{video_id}.*"):
                        if f.suffix in (".mp4", ".mkv", ".webm"): 
                            log.info(f"✅ Download successful: {f.name}")
                            return str(f)
                else:
                    log.error(f"❌ yt-dlp failed for format {fmt}. Return code: {r.returncode}")
                    if r.stderr:
                        log.error(f"Error output:\n{r.stderr[:1000]}")
                        
            except Exception as e:
                log.error(f"❌ yt-dlp exception for format {fmt}: {e}")
                
        raise RuntimeError("Download failed across all formats. Check logs above for details.")

    def extract_and_transcribe(self, video_path):
        log.info("Extracting audio and transcribing...")
        audio_path = str(self.tmp_dir / "audio.wav")
        subprocess.run(
            ["ffmpeg", "-y", "-i", video_path, "-vn", "-acodec", "pcm_s16le", "-ar", "16000", "-ac", "1", audio_path], 
            check=True, capture_output=True
        )
        segments, _ = self.whisper_model.transcribe(
            audio_path, 
            language="en", 
            vad_filter=True, 
            vad_parameters={"min_silence_duration_ms": 500, "speech_pad_ms": 200}, 
            beam_size=5, 
            condition_on_previous_text=False
        )
        res = [{"start": s.start, "end": s.end, "text": s.text.strip()} for s in segments]
        gc.collect()
        return res

    def process_full_video(self, video_path, full_srt_path):
        log.info("Rendering video...")
        output_path = str(self.tmp_dir / "full_subtitled.mp4")
        
        has_subtitles = os.path.exists(full_srt_path) and os.path.getsize(full_srt_path) > 0
        
        base_filter = (
            f"[0:v]split=2[orig1][orig2];"
            f"[orig1]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,boxblur=20:3[bg];"
            f"[orig2]scale=1080:1920:force_original_aspect_ratio=decrease[fg];"
            f"[bg][fg]overlay=(W-w)/2:(H-h)/2[vid]"
        )

        if has_subtitles:
            log.info("✅ Subtitle file is valid. Rendering WITH subtitles...")
            srt_escaped = full_srt_path.replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'")
            style = "FontName=Vazir,FontSize=14,PrimaryColour=&H0000FFFF,OutlineColour=&H80000000,BorderStyle=3,BackColour=&H80000000,Outline=1,Shadow=0,MarginV=40,Alignment=2"
            
            filter_complex = f"{base_filter};[vid]subtitles={srt_escaped}:fontsdir=/home/runner/.fonts:force_style='{style}'[vout]"
        else:
            log.warning("⚠️ Subtitle file is empty or missing. Rendering WITHOUT subtitles...")
            filter_complex = f"{base_filter};[vid]copy[vout]"

        result = subprocess.run(
            ["ffmpeg", "-y", "-i", video_path, "-filter_complex", filter_complex, "-map", "[vout]", "-map", "0:a:0?", "-c:v", "libx264", "-preset", "fast", "-crf", "23", "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", output_path], 
            capture_output=True, timeout=1800
        )
        
        if result.returncode != 0: 
            raise RuntimeError(f"ffmpeg failed: {result.stderr.decode()[-500:]}")
            
        gc.collect()
        return output_path

    def get_best_frame(self, video_path):
        try: 
            import cv2
        except ImportError: 
            cv2 = None
            
        res = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", video_path], 
            capture_output=True, text=True
        )
        try: 
            duration = float(res.stdout.strip())
        except: 
            duration = 10.0
            
        best_score, best_frame_path = -1, None
        for i in range(1, 10):
            seek = (duration / 10) * i
            frame_path = str(self.tmp_dir / f"frame_test_{i}.jpg")
            subprocess.run(
                ["ffmpeg", "-y", "-ss", str(seek), "-i", video_path, "-vframes", "1", "-q:v", "2", frame_path], 
                check=True, capture_output=True
            )
            if os.path.exists(frame_path) and cv2 is not None:
                img = cv2.imread(frame_path)
                if img is not None:
                    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
                    score = cv2.Laplacian(gray, cv2.CV_64F).var() + (np.mean(gray) * 2)
                    if score > best_score: 
                        best_score, best_frame_path = score, frame_path
        return best_frame_path or str(self.tmp_dir / "frame_test_1.jpg")