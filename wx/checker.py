# -*- coding: utf-8 -*-
"""בודק הגייה: מודל של Gemini מקשיב לכל הגרסאות בבקשה אחת, מדווח טעויות ובוחר את הטובה. לא משנה טקסט."""
import base64
import json
import os
import re
import time
import urllib.error

from .util import http_post, warn
from .voice_gemini import URL

PROMPT = """You are a strict Hebrew diction editor. You get {n} takes (in order: take 1 to take {n}) of the same
Hebrew weather broadcast, then the intended text (vowel points show the intended pronunciation).
Listen to every take fully. For each take report only clear errors you actually hear: any number before "ma'alot" not in the
feminine form (esre, never asar or eser; listen closely to "ahat esre"), any number before "milimetrim" or
"santimetrim" not in the masculine form, or any number distorted; swallowed or blurred consonants (especially khet heard as he,
e.g. "habit'honi" instead of "habitkhoni"); wrong vowel or stress; skipped or added words.
Do not report style, speed or acceptable colloquial speech. Already approved, never report: "yirei hashem",
"parshat" or "parashat", "bet" or "beyt" for the letter name.
The Hebrew calendar date is spoken as letter names (e.g. "kaf bet betevet"); report it if spoken as a number or with "khaf".
Also approved:
the voice, the wording. Then choose the clearest and most natural take.
Answer with JSON only:
{{"takes":[{{"take":1,"errors":[{{"time":"0:00","heard":"...","expected":"..."}}]}}],"best":1}}

Intended text:
"""


def _text_of(reply):
    return "".join(c.get("text", "") for s in reply.get("steps", []) if s.get("type") == "model_output"
                   for c in s.get("content", []) if c.get("type") == "text")


def parse(answer, n):
    """תשובת הבודק -> (רשימת טעויות לכל גרסה, אינדקס הגרסה הטובה)."""
    m = re.search(r"\{.*\}", answer, re.S)
    if not m:
        raise ValueError("תשובת הבודק לא ברורה: " + answer[:200])
    j = json.loads(m.group(0))
    errors = {int(t["take"]): list(t.get("errors") or []) for t in j["takes"]}
    if sorted(errors) != list(range(1, n + 1)):
        raise ValueError(f"הבודק לא בדק את כל {n} הגרסאות")
    errors = [errors[k] for k in range(1, n + 1)]
    best = j.get("best")
    # הכי פחות טעויות; בשוויון - הבחירה של הבודק
    pick = min(range(n), key=lambda i: (len(errors[i]), i + 1 != best))
    return errors, pick


def choose(paths, text, models, minutes=8):
    """זורק אם אף מודל לא ענה בתוך הזמן."""
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    content = []
    for p in paths:
        with open(p, "rb") as f:
            mime = "audio/wav" if p.endswith(".wav") else "audio/mp3"
            content.append({"type": "audio", "data": base64.b64encode(f.read()).decode("ascii"), "mime_type": mime})
    content.append({"type": "text", "text": PROMPT.format(n=len(paths)) + text})
    deadline, last, dead = time.time() + minutes * 60, "לא הוגדר מודל בדיקה", set()
    while time.time() < deadline and len(dead) < len(models):
        for model in models:
            if model in dead or time.time() >= deadline:
                continue
            body = json.dumps({"model": model, "input": [{"type": "user_input", "content": content}]}).encode("utf-8")
            try:
                reply = http_post(URL, body, {"x-goog-api-key": key, "Content-Type": "application/json"}, timeout=240)
                result = parse(_text_of(json.loads(reply)), len(paths))
                return result + (model,)
            except urllib.error.HTTPError as e:
                info = e.read()[:300].decode("utf-8", "replace")
                last = f"{model}: {e.code} {info}"
                if e.code in (400, 403, 404) or "per day" in info:
                    dead.add(model)  # אין טעם לנסות שוב היום
            except Exception as e:  # noqa: BLE001
                last = f"{model}: {e}"
            warn("בודק ההגייה נכשל:", last[:200])
        if len(dead) < len(models):
            time.sleep(30)
    raise RuntimeError(last)


def report(errors):
    if errors is None:
        return "בדיקת ההגייה לא רצה."
    if not errors:
        return "בדיקת ההגייה: לא נמצאו טעויות."
    return "בדיקת ההגייה מצאה:\n" + "\n".join(
        f"  {e.get('time', '?')}  נשמע: {e.get('heard', '?')}  צריך: {e.get('expected', '?')}" for e in errors)
