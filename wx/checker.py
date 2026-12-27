# -*- coding: utf-8 -*-
"""בודק הגייה: מודל של Gemini מקשיב להקלטה ומדווח טעויות. הוא לא משנה טקסט."""
import base64
import json
import os
import re
import urllib.error

from .util import http_post, warn
from .voice_gemini import URL

PROMPT = """You are a strict Hebrew diction editor. Listen to this Hebrew weather broadcast and compare it
with the intended text below (vowel points show the intended pronunciation).
Report ONLY clear errors you actually hear: wrong vowel, khaf instead of kaf (or the reverse), wrong number
or gender, skipped or added words. Do not report style, speed, or acceptable colloquial pronunciation.
The listener already approved these - never report them: "יראי השם" said as "yirei hashem", the voice,
the wording itself.
Answer with a JSON array only, no other text: [{"time":"0:00","heard":"...","expected":"..."}].
If there are no clear errors answer [].

Intended text:
"""


def _text_of(reply):
    return "".join(c.get("text", "") for s in reply.get("steps", []) if s.get("type") == "model_output"
                   for c in s.get("content", []) if c.get("type") == "text")


def parse(answer):
    m = re.search(r"\[.*\]", answer, re.S)
    if not m:
        raise ValueError("תשובת הבודק לא ברורה: " + answer[:200])
    return [e for e in json.loads(m.group(0)) if isinstance(e, dict)]


def check(audio_path, text, models):
    """מחזיר רשימת טעויות. זורק אם אף מודל לא זמין."""
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    with open(audio_path, "rb") as f:
        data = base64.b64encode(f.read()).decode("ascii")
    mime = "audio/wav" if audio_path.endswith(".wav") else "audio/mp3"
    last = None
    for model in models:
        body = json.dumps({"model": model, "input": [{"type": "user_input", "content": [
            {"type": "audio", "data": data, "mime_type": mime},
            {"type": "text", "text": PROMPT + text}]}]}).encode("utf-8")
        try:
            reply = http_post(URL, body, {"x-goog-api-key": key, "Content-Type": "application/json"}, timeout=240)
            return parse(_text_of(json.loads(reply)))
        except urllib.error.HTTPError as e:
            last = f"{model}: {e.code} {e.read()[:300].decode('utf-8', 'replace')}"
        except Exception as e:  # noqa: BLE001
            last = f"{model}: {e}"
        warn("בודק ההגייה נכשל:", last)
    raise RuntimeError(last or "לא הוגדר מודל בדיקה")


def report(errors):
    if errors is None:
        return "בדיקת ההגייה לא רצה."
    if not errors:
        return "בדיקת ההגייה: לא נמצאו טעויות."
    return "בדיקת ההגייה מצאה:\n" + "\n".join(
        f"  {e.get('time', '?')}  נשמע: {e.get('heard', '?')}  צריך: {e.get('expected', '?')}" for e in errors)
