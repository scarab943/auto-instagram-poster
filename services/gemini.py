from google import genai
import json, time, logging, re
from core.config import Config

log = logging.getLogger(__name__)

class GeminiService:
    def __init__(self):
        self.clients = [genai.Client(api_key=k) for k in Config.GEMINI_KEYS]
        self.idx = 0

    def _get_client(self):
        if not self.clients: return None
        client = self.clients[self.idx]
        self.idx = (self.idx + 1) % len(self.clients)
        return client

    def generate_light_post_data(self, video_title_en, part_text):
        fallback = {"cover_title_en": " ".join(video_title_en.split()[:5]), "summary_fa": part_text[:100] + "..."}
        client = self._get_client()
        if not client: return fallback

        prompt = f"""You are an expert Instagram manager.
Based on this title: "{video_title_en}" and this text: "{part_text[:500]}", provide:
1. "cover_title_en": A VERY SHORT English title (MAXIMUM 5 words). MUST BE IN ENGLISH. DO NOT USE PERSIAN.
2. "summary_fa": A short 1-2 line engaging Persian summary.
Return ONLY a valid JSON object with these 2 keys."""

        try:
            response = client.models.generate_content(model="gemini-3.8-flash", contents=prompt)
            text = response.text.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip()
            data = json.loads(text)
            cover_title = data.get("cover_title_en", fallback["cover_title_en"])
            if re.search(r'[\u0600-\u06FF]', cover_title):
                cover_title = fallback["cover_title_en"]
            return {
                "cover_title_en": cover_title,
                "summary_fa": data.get("summary_fa", fallback["summary_fa"])
            }
        except Exception as e:
            log.warning(f"Gemini error: {e}")
            return fallback

    def generate_carousel_data(self, video_title_en, full_text):
        fallback = {
            "hook_title": "گفتگویی که مسیر زندگی‌اش را تغییر داد...",
            "dialogue_1": "+ چرا هر کاری می‌کنم، نتیجه نمی‌گیرم؟\n- چون به جای ایمان به مسیر، فقط منتظر نتیجه هستی.",
            "dialogue_2": "+ پس باید چیکار کنم؟\n- بذرت را بکار و به زمان اعتماد کن. رشد در سکوت اتفاق می‌افتد.",
            "dialogue_3": "+ یعنی باید صبر کنم؟\n- صبر کن، اما دست از تلاش برندار. این راز موفقیت است.",
            "takeaway": "تغییر واقعی، از درون و با صبر شروع می‌شود.",
            "closing": "پایان این گفتگو، آغازی برای تغییر درون ماست."
        }
        client = self._get_client()
        if not client: return fallback

        prompt = f"""You are an expert Instagram content creator.
Based on this video title: "{video_title_en}" and this full transcript: "{full_text[:2500]}", provide a JSON object with:
1. "hook_title": A very catchy, curiosity-inducing Persian title for the first slide (MAXIMUM 8 words).
2. "dialogue_1": First dialogue. Use `+` for speaker 1 and `-` for speaker 2. Format: "+ [text]\n- [text]"
3. "dialogue_2": Middle dialogue. Format: "+ [text]\n- [text]"
4. "dialogue_3": Final dialogue. Format: "+ [text]\n- [text]"
5. "takeaway": The ultimate lesson in a short, punchy Persian sentence (MAXIMUM 10 words).
6. "closing": A deep, philosophical closing sentence to end the post peacefully (MAXIMUM 10 words). NO commands like "save" or "watch".
Return ONLY a valid JSON object with these 6 keys."""

        try:
            response = client.models.generate_content(model="gemini-3.8-flash", contents=prompt)
            text = response.text.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip()
            data = json.loads(text)
            return {
                "hook_title": data.get("hook_title", fallback["hook_title"]),
                "dialogue_1": data.get("dialogue_1", fallback["dialogue_1"]),
                "dialogue_2": data.get("dialogue_2", fallback["dialogue_2"]),
                "dialogue_3": data.get("dialogue_3", fallback["dialogue_3"]),
                "takeaway": data.get("takeaway", fallback["takeaway"]),
                "closing": data.get("closing", fallback["closing"])
            }
        except Exception as e:
            log.warning(f"Gemini carousel error: {e}")
            return fallback