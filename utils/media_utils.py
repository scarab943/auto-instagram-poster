import os, textwrap, glob
from PIL import Image, ImageDraw, ImageFont, ImageFilter
from core.config import Config
import logging
log = logging.getLogger(__name__)

def create_masterpiece_cover(best_cover_frame, cover_title_en, part_num, total_parts, output_path):
    try:
        bg = Image.open(best_cover_frame).convert("RGB").resize((1080, 1920), Image.LANCZOS).filter(ImageFilter.GaussianBlur(25))
        fg = Image.open(best_cover_frame).convert("RGB")
        fg.thumbnail((1080, 1920), Image.LANCZOS)
        bg.paste(fg, ((1080 - fg.width) // 2, (1920 - fg.height) // 2))
        img = bg
        box_top, box_bottom = int(1920 * 0.35), int(1920 * 0.65)
        overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
        ImageDraw.Draw(overlay).rectangle([0, box_top, 1080, box_bottom], fill=(0, 0, 0, 200))
        img = Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB")
        draw = ImageDraw.Draw(img)

        font_file = "/home/runner/.fonts/Vazir-Bold.ttf"
        if not os.path.exists(font_file):
            fonts = glob.glob(os.path.expanduser("~/.fonts/*.ttf"))
            if fonts: font_file = fonts[0]
            else: font_file = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"

        font_size, wrap_width = (int(1080 * 0.06), 22) if len(cover_title_en) > 25 else (int(1080 * 0.09), 14)
        try:
            font_title = ImageFont.truetype(font_file, font_size)
            font_badge = ImageFont.truetype(font_file, int(1080 * 0.09))
        except:
            font_title = ImageFont.load_default()
            font_badge = ImageFont.load_default()

        wrapped = textwrap.fill(cover_title_en, width=wrap_width)
        bbox = draw.multiline_textbbox((0, 0), wrapped, font=font_title, align="center")
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        tx, ty = (1080 - tw) // 2, box_top + (box_bottom - box_top - th) // 2 - 50
        draw.multiline_text((tx + 4, ty + 4), wrapped, font=font_title, fill=(0, 0, 0), align="center")
        draw.multiline_text((tx, ty), wrapped, font=font_title, fill=(255, 255, 255), align="center")

        badge_text = f"EPISODE {part_num} OF {total_parts}"
        bbox_b = draw.textbbox((0, 0), badge_text, font=font_badge)
        bw, bh = bbox_b[2] - bbox_b[0], bbox_b[3] - bbox_b[1]
        bx, by = (1080 - bw) // 2, ty + th + 40
        draw.rounded_rectangle([bx - 30, by - 15, bx + bw + 30, by + bh + 15], radius=20, fill=(255, 215, 0))
        draw.text((bx, by), badge_text, font=font_badge, fill=(0, 0, 0))
        img.save(output_path, "JPEG", quality=95)
        return True
    except Exception as e:
        log.error(f"Cover failed: {e}")
        return False

def create_carousel_images(carousel_data, output_dir):
    try:
        # 🌟 ۶ اسلاید
        texts = [
            carousel_data.get("hook_title", "گفتگویی که همه چیز را تغییر داد..."),
            carousel_data.get("dialogue_1", ""),
            carousel_data.get("dialogue_2", ""),
            carousel_data.get("dialogue_3", ""),
            carousel_data.get("takeaway", ""),
            "برای شنیدن این گفتگوی ناب، ریلز را پلی کنید! 🎬"
        ]
        
        paths = []
        
        font_file = "/home/runner/.fonts/Vazir-Bold.ttf"
        if not os.path.exists(font_file):
            fonts = glob.glob(os.path.expanduser("~/.fonts/*.ttf"))
            if fonts: font_file = fonts[0]
            else: font_file = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"

        gradients = [
            ((20, 20, 35), (50, 20, 60)),   
            ((15, 32, 39), (32, 58, 67)),   
            ((34, 15, 25), (65, 20, 30)),   
            ((20, 30, 48), (36, 59, 85)),   
            ((25, 20, 20), (55, 40, 40)),   
            ((30, 40, 30), (50, 70, 50))    
        ]

        for i, text in enumerate(texts):
            img = Image.new("RGB", (1080, 1350))
            draw = ImageDraw.Draw(img)
            top_color, bottom_color = gradients[i % len(gradients)]
            
            for y in range(1350):
                r = int(top_color[0] + (bottom_color[0] - top_color[0]) * (y / 1350))
                g = int(top_color[1] + (bottom_color[1] - top_color[1]) * (y / 1350))
                b = int(top_color[2] + (bottom_color[2] - top_color[2]) * (y / 1350))
                draw.line([(0, y), (1080, y)], fill=(r, g, b))

            glass = Image.new("RGBA", (900, 900), (255, 255, 255, 15))
            glass = glass.filter(ImageFilter.GaussianBlur(10))
            mask = Image.new("L", (900, 900), 0)
            ImageDraw.Draw(mask).rounded_rectangle([0, 0, 900, 900], radius=40, fill=255)
            img.paste(glass, (90, 225), mask)
            
            draw.rounded_rectangle([90, 225, 990, 1125], radius=40, outline=(255, 255, 255, 50), width=2)

            # تنظیم فونت و رنگ
            if i == 0:
                font_size, wrap_width = 75, 18
            elif i in [1, 2, 3]:
                font_size, wrap_width = 45, 35  # فونت کوچیک‌تر برای دیالوگ‌های طولانی
            else:
                font_size, wrap_width = 55, 28

            try:
                fnt = ImageFont.truetype(font_file, font_size)
                font_small = ImageFont.truetype(font_file, 30)
            except:
                fnt = ImageFont.load_default()
                font_small = ImageFont.load_default()

            wrapped = textwrap.fill(text, width=wrap_width)
            lines = wrapped.split('\n')
            
            # محاسبه ارتفاع
            line_height = font_size + 25
            total_height = len(lines) * line_height
            ty = 225 + (900 - total_height) // 2

            for line in lines:
                # 🌟 تشخیص رنگ بر اساس علامت + یا -
                if line.strip().startswith("+"):
                    color = (100, 255, 100) # سبز نئونی برای شخصیت اول
                elif line.strip().startswith("-"):
                    color = (255, 215, 0) # زرد طلایی برای شخصیت دوم
                else:
                    color = (255, 255, 255) # سفید برای بقیه
                
                line_bbox = draw.textbbox((0, 0), line, font=fnt)
                tw = line_bbox[2] - line_bbox[0]
                tx = (1080 - tw) // 2
                
                # سایه و متن اصلی
                draw.text((tx + 2, ty + 2), line, font=fnt, fill=(0, 0, 0))
                draw.text((tx, ty), line, font=fnt, fill=color)
                ty += line_height

            if i < 5:
                draw.text((750, 1200), "ورق بزن 👉", font=font_small, fill=(200, 200, 200))
            else:
                draw.text((450, 1200), "ذخیره کن 📌", font=font_small, fill=(255, 215, 0))
            
            page_text = f"{i+1} / 6"
            draw.text((900, 1280), page_text, font=font_small, fill=(150, 150, 150))
            
            path = os.path.join(output_dir, f"carousel_slide_{i+1}.jpg")
            img.save(path, "JPEG", quality=95)
            paths.append(path)
            
        return paths
    except Exception as e:
        log.error(f"Carousel generation failed: {e}")
        return []

def format_time(seconds):
    if seconds < 0: seconds = 0
    ms = int((seconds - int(seconds)) * 1000)
    return f"{int(seconds)//3600:02d}:{int(seconds)//60%60:02d}:{int(seconds)%60:02d},{ms:03d}"

def build_full_srt(segments, output_path):
    with open(output_path, "w", encoding="utf-8") as f:
        idx, prev_end = 1, 0.0
        for seg in segments:
            rel_start = max(prev_end, seg["start"])
            if seg["end"] <= rel_start: continue
            f.write(f"{idx}\n{format_time(rel_start)} --> {format_time(seg['end'])}\n{seg['text']}\n\n")
            idx += 1; prev_end = seg["end"]

def merge_and_split_segments(segments, max_chars=150):
    merged, current = [], None
    for seg in segments:
        if current is None: current = {"start": seg["start"], "end": seg["end"], "text": seg["text"]}
        else:
            if len(current["text"]) + len(seg["text"]) + 1 <= max_chars:
                current["text"] += " " + seg["text"]; current["end"] = seg["end"]
            else:
                merged.append(current); current = {"start": seg["start"], "end": seg["end"], "text": seg["text"]}
    if current: merged.append(current)
    final_segments = []
    for seg in merged:
        text = seg["text"].replace("\n", " ").strip()
        if len(text) <= Config.MAX_CHARS_PER_SUB: final_segments.append(seg)
        else:
            words = text.split(); chunks, cur_words, cur_len = [], [], 0
            for w in words:
                if cur_len + len(w) + 1 <= Config.MAX_CHARS_PER_SUB:
                    cur_words.append(w); cur_len += len(w) + 1
                else:
                    if cur_words: chunks.append(" ".join(cur_words))
                    cur_words = [w]; cur_len = len(w) + 1
            if cur_words: chunks.append(" ".join(cur_words))
            total_dur = seg["end"] - seg["start"]; total_chars = sum(len(c) for c in chunks); cur_time = seg["start"]
            for chunk in chunks:
                dur = (len(chunk) / total_chars) * total_dur if total_chars else 0
                final_segments.append({"start": cur_time, "end": cur_time + dur, "text": chunk}); cur_time += dur
    return final_segments