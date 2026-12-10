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
        
        # 🌟 بذار instagrapi خودش دستگاه رو بر اساس سشن تشخیص بده
        log.info("Logging into Instagram by sessionid...")
        cl.login_by_sessionid(Config.INSTAGRAM_SESSIONID)
        
        # مکث کوتاه بعد از لاگین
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
            
            log.info(f"Uploading Carousel to Instagram ({len(paths)} images)...")
            media = cl.album_upload(paths, caption)
            log.info(f"✅ Carousel upload successful! Media PK: {media.pk}")
            return True
        except Exception as e:
            log.error(f"❌ Carousel upload failed: {e}")
            return False