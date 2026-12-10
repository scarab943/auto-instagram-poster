import os
import time
from pathlib import Path
from instagrapi import Client
from core.config import Config
import logging

log = logging.getLogger(__name__)

class InstagramService:
    @staticmethod
    def _get_client():
        cl = Client()
        
        # 🌟 ترفند: جا زدن خود به عنوان یک گوشی واقعی سامسونگ (با version_code اصلاح شده)
        cl.set_device({
            "app_version": "269.0.0.18.75",
            "version_code": "314665256", # 🌟 این خط اضافه شد
            "android_version": 26,
            "android_release": "8.0.0",
            "dpi": "480dpi",
            "resolution": "1080x1920",
            "manufacturer": "samsung",
            "device": "SM-G930F",
            "model": "herolte",
            "cpu": "samsungexynos8890"
        })
        cl.set_user_agent("Instagram 269.0.0.18.75 Android (26/8.0.0; 480dpi; 1080x1920; samsung; SM-G930F; herolte; samsungexynos8890; en_US; 314665256)")
        
        log.info("Logging into Instagram by sessionid...")
        cl.login_by_sessionid(Config.INSTAGRAM_SESSIONID)
        
        # یه مکث کوتاه برای اینکه اینستاگرام فکر کنه ربات داره صفحه رو لود میکنه
        time.sleep(3) 
        
        return cl

    @staticmethod
    def upload_reel(video_path, caption, thumbnail_path, part_num, total_parts):
        if Config.DRY_RUN:
            log.info(f"[DRY_RUN] Would upload part {part_num}/{total_parts} to Instagram")
            return True
        
        if not Config.INSTAGRAM_SESSIONID:
            log.error("INSTAGRAM_SESSIONID is missing!")
            return False

        try:
            cl = InstagramService._get_client()
            kwargs = {}
            if thumbnail_path and os.path.exists(thumbnail_path):
                kwargs["thumbnail"] = Path(thumbnail_path)
                
            log.info(f"Uploading Reel to Instagram...")
            media = cl.clip_upload(Path(video_path), caption, **kwargs)
            log.info(f"✅ Instagram upload successful! Media PK: {media.pk}")
            return True
        except Exception as e:
            log.error(f"❌ Instagram upload failed: {e}")
            return False

    @staticmethod
    def upload_carousel(image_paths, caption):
        if Config.DRY_RUN:
            log.info(f"[DRY_RUN] Would upload carousel with {len(image_paths)} images.")
            return True
            
        if not Config.INSTAGRAM_SESSIONID:
            return False

        try:
            cl = InstagramService._get_client()
            paths = [Path(p) for p in image_paths]
            
            # 🌟 تبدیل مسیرها به فرمت مناسب برای آلبوم
            log.info(f"Uploading Carousel to Instagram ({len(paths)} images)...")
            media = cl.album_upload(paths, caption)
            log.info(f"✅ Carousel upload successful! Media PK: {media.pk}")
            return True
        except Exception as e:
            log.error(f"❌ Carousel upload failed: {e}")
            return False