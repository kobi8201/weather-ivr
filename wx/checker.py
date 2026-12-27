# -*- coding: utf-8 -*-
"""בודק הגייה: מודל של Gemini מקשיב להקלטה ומדווח טעויות. הוא לא משנה טקסט."""
import base64
import json
import os
import re
import time
import urllib.error
from concurrent.futures import ThreadPoolExecutor

from .util import http_post, warn
from .voice_gemini import URL

PROMPT = """You are a strict Hebrew diction editor. Listen to this Hebrew weather broadcast and compare it
with the intended text below (vowel points show the intended pronunciation).
Report ONLY clear errors you actually hear: wrong vowel, khaf instead of kaf (or the reverse), wrong number
or gender, skipped or added words, swallowed, slurred or blurred consonants (for example khet heard as he:
"habit'honi" instead of "habitkhoni"), and any word that is not crisp and fully articulated. Do not report style, speed, or acceptable colloquial pronunciation.
The listener already approved these - never report them: "יראי השם" said as "yirei hashem", the voice,
the wording itself.
Answer with a JSON array only, no other text: [{"time":"0:00","heard":"...","expected":"..."}].
If there are no clear errors answer [].

Intended text:
"""


NUMBERS_PROMPT = """Listen to this Hebrew weather broadcast. List EVERY number spoken, in order, exactly as you
hear it. Do not correct it to what would be grammatical. For each: time, region or context, heard (Latin
transliteration), value (integer), gender ("f" for esre/shalosh/arba/chamesh/esser forms, "m" for
asar/shlosha/arba'a/chamisha/asara forms, "n" if both are the same), clear (false if the word is distorted,
has wrong vowels or wrong stress).
Answer with a JSON array only: [{"time":"0:00","context":"...","heard":"...","value":0,"gender":"f","clear":true}]"""


def _text_of(reply):
    return "".join(c.get("text", "") for s in reply.get("steps", []) if s.get("type") == "model_output"
                   for c in s.get("content", []) if c.get("type") == "text")


def parse(answer):
    m = re.search(r"\[.*\]", answer, re.S)
    if not m:
        raise ValueError("תשובת הבודק לא ברורה: " + answer[:200])
    return [e for e in json.loads(m.group(0)) if isinstance(e, dict)]


def _ask(data, mime, prompt, models):
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    last = None
    for k, model in enumerate(list(models) * 3):
        if k and k % len(models) == 0:
            time.sleep(15)  # עומס זמני בשרת
        body = json.dumps({"model": model, "input": [{"type": "user_input", "content": [
            {"type": "audio", "data": data, "mime_type": mime},
            {"type": "text", "text": prompt}]}]}).encode("utf-8")
        try:
            reply = http_post(URL, body, {"x-goog-api-key": key, "Content-Type": "application/json"}, timeout=90)
            return parse(_text_of(json.loads(reply)))
        except urllib.error.HTTPError as e:
            last = f"{model}: {e.code} {e.read()[:300].decode('utf-8', 'replace')}"
        except Exception as e:  # noqa: BLE001
            last = f"{model}: {e}"
        warn("בודק ההגייה נכשל:", last)
    raise RuntimeError(last or "לא הוגדר מודל בדיקה")


def number_errors(heard, expected):
    """heard - מה שהבודק שמע בלי לראות את הטקסט; expected - רשימת (ערך, זכר?) לפי הסדר."""
    errors = []
    for h in heard:
        if h.get("clear") is False:
            errors.append({"time": h.get("time"), "heard": h.get("heard"), "expected": "מספר ברור"})
    got = [h.get("value") for h in heard]
    if got != [v for v, _ in expected]:
        errors.append({"time": "?", "heard": f"מספרים {got}", "expected": str([v for v, _ in expected])})
        return errors
    for h, (v, male) in zip(heard, expected):
        if h.get("gender") == ("f" if male else "m"):
            errors.append({"time": h.get("time"), "heard": h.get("heard"), "expected": f"{v} ב{'זכר' if male else 'נקבה'}"})
    return errors


def check(audio_path, text, models, expected=None):
    """מחזיר רשימת טעויות. זורק אם אף מודל לא זמין."""
    with open(audio_path, "rb") as f:
        data = base64.b64encode(f.read()).decode("ascii")
    mime = "audio/wav" if audio_path.endswith(".wav") else "audio/mp3"
    with ThreadPoolExecutor(2) as pool:
        words = pool.submit(_ask, data, mime, PROMPT + text, models)
        nums = pool.submit(_ask, data, mime, NUMBERS_PROMPT, models)
        errors, heard = words.result(), nums.result()
    return errors + (number_errors(heard, expected) if expected else [])


def report(errors):
    if errors is None:
        return "בדיקת ההגייה לא רצה."
    if not errors:
        return "בדיקת ההגייה: לא נמצאו טעויות."
    return "בדיקת ההגייה מצאה:\n" + "\n".join(
        f"  {e.get('time', '?')}  נשמע: {e.get('heard', '?')}  צריך: {e.get('expected', '?')}" for e in errors)
