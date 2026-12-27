# -*- coding: utf-8 -*-
"""הקראה בקול של Gemini (Charon). המפתח מגיע ממשתנה הסביבה GEMINI_API_KEY."""
import base64
import json
import os

from .util import http_post, retry

URL = "https://generativelanguage.googleapis.com/v1beta/interactions"
MODEL = "gemini-3.8-flash-tts"


def build_body(text, voice):
    return {
        "model": MODEL,
        "input": [{"type": "user_input", "content": [{"type": "text", "text": text}]}],
        "response_format": {"type": "audio"},
        "generation_config": {"speech_config": [{"voice": voice}]},
    }


def extract_audio(reply):
    for step in reply.get("steps", []):
        if step.get("type") == "model_output":
            for c in step.get("content", []):
                if c.get("type") == "audio" and c.get("data"):
                    return base64.b64decode(c["data"])
    raise RuntimeError("Gemini לא החזיר שמע")


def synth(text, path, voice="Charon"):
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not key:
        raise RuntimeError("חסר GEMINI_API_KEY")
    body = json.dumps(build_body(text, voice)).encode("utf-8")

    def go():
        reply = http_post(URL, body, {"x-goog-api-key": key, "Content-Type": "application/json"}, timeout=240)
        audio = extract_audio(json.loads(reply))
        if len(audio) < 500_000 or audio[:4] != b"RIFF":  # מהדורה מלאה היא כמה מגה
            raise RuntimeError("קובץ הקול קצר או לא תקין")
        return audio

    audio = retry(go, tries=3, delay=20, what="Gemini TTS")
    with open(path, "wb") as f:
        f.write(audio)
    return path
