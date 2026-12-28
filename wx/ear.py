# -*- coding: utf-8 -*-
"""בדיקה שנייה להקלטות, בלי Gemini: יציבות הקול, ומספרים שנאמרו לא נכון או דולגו.

נוסף אחרי 28/12/2026: הבודק של Gemini אישר גרסה שבה הקול השתנה ונאמר "אחת עשר" במקום "אחת עשרה".
דורש numpy ו-faster-whisper. מה שלא מותקן - מדלגים עליו.
"""
import difflib
import re
import wave

from .util import log, warn

MODEL = "ivrit-ai/whisper-large-v3-turbo-ct2"
# יחס בין הגובה בקצה העליון לגובה הרגיל: בהקלטה המאושרת כ-1.3, בהקלטה שהקול השתנה בה כ-1.7
MAX_SPREAD = 1.55
NIKUD = re.compile("[\u0591-\u05c7]")
NUMBERS = {"אחת", "שתים", "שתיים", "שלוש", "ארבע", "חמש", "שש", "שבע", "שמונה", "תשע", "עשר", "עשרה",
           "עשרים", "שלושים", "ארבעים"}


def load(path):
    import numpy as np
    with wave.open(path) as w:
        sr, ch = w.getframerate(), w.getnchannels()
        x = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768
    return x[::ch], sr


def pitch_spread(path):
    """אחוזון 90 של גובה הקול חלקי החציון. קול יציב = נמוך."""
    import numpy as np
    x, sr = load(path)
    n, hop = int(.04 * sr), int(.02 * sr)
    lo, hi, win, f0 = sr // 300, sr // 65, np.hanning(n), []
    for i in range(0, len(x) - n, hop):
        s = x[i:i + n]
        if np.sqrt((s * s).mean()) < .02:
            continue
        a = np.fft.irfft(np.abs(np.fft.rfft(s * win, 2 * n)) ** 2)[:n]
        k = lo + int(a[lo:hi].argmax())
        if a[k] > .45 * a[0]:
            f0.append(sr / k)
    return float(np.percentile(f0, 90) / np.median(f0))


def number_words(text):
    out = []
    for w in re.findall("[א-ת]+", NIKUD.sub("", text)):
        for cand in (w, w[1:] if w[0] in "ולב" else w):
            if cand in NUMBERS:
                out.append("שתים" if cand == "שתיים" else cand)
                break
    return out


def compare(text, heard):
    """הבדלים בין המספרים בטקסט למספרים שנשמעו, במבנה של הבודק."""
    a, b = number_words(text), number_words(heard)
    return [{"time": "?", "heard": " ".join(b[max(0, j1 - 1):j2]) or "חסר", "expected": " ".join(a[max(0, i1 - 1):i2])}
            for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes() if op != "equal"]


def check(path, text, listen=True):
    """רשימת בעיות בהקלטה. קול לא יציב נספר ככמה טעויות, כדי שגרסה כזו תיבחר רק אם אין אחרת."""
    out = []
    try:
        spread = pitch_spread(path)
        log(f"יציבות הקול: {spread:.2f} (עד {MAX_SPREAD} תקין)")
        if spread > MAX_SPREAD:
            return [{"time": "-", "heard": "הקול משתנה במהלך ההקלטה", "expected": "קול אחיד"}] * 5
    except Exception as e:  # noqa: BLE001
        warn("בדיקת יציבות הקול לא רצה:", e)
    if listen:
        try:
            heard = transcribe(path)
            out += compare(text, heard) + word_changes(text, heard)
        except Exception as e:  # noqa: BLE001
            warn("בדיקת המספרים לא רצה:", e)
    else:  # שלא תנצח גרסה רק מפני שלא האזינו לה
        out.append({"time": "-", "heard": "המספרים לא נבדקו (אין זמן)", "expected": "בדיקה"})
    return out


def word_changes(text, heard):
    """מילים שנוספו (למשל "תודה" באמצע) או קטע שדולג. מילה שנשמעה אחרת לא נספרת - זו לרוב טעות תמלול."""
    a, b = (re.findall("[א-ת]+", NIKUD.sub("", t)) for t in (text, heard))
    out = []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if op == "insert":
            out.append({"time": "?", "heard": "נוסף: " + " ".join(b[j1:j2]), "expected": "בלי זה"})
        elif op == "delete" and i2 - i1 > 1:
            out.append({"time": "?", "heard": "חסר", "expected": " ".join(a[i1:i2])})
    return out


_model = None


def transcribe(path):
    """תמלול שבו המספרים נכתבים במילים (בלי ספרות), כדי לשמוע עשר / עשרה."""
    global _model
    import numpy as np
    from faster_whisper import WhisperModel
    if _model is None:
        _model = WhisperModel(MODEL, device="cpu", compute_type="int8")
    x, sr = load(path)
    digits = [i for t, i in _model.hf_tokenizer.get_vocab().items()
              if not t.startswith("<|") and any(c.isdigit() for c in t)]
    out = []
    for part in chunks(x, sr):
        n = int(len(part) * 16000 / sr)
        y = (np.fft.irfft(np.fft.rfft(part)[:n // 2 + 1], n) * n / len(part)).astype(np.float32)
        segs, _ = _model.transcribe(y, language="he", beam_size=2, temperature=0.0, suppress_tokens=[-1] + digits,
                                    without_timestamps=True, condition_on_previous_text=False)
        out += [s.text.strip() for s in segs]
    return " ".join(out)


def chunks(x, sr, low=18, high=28):
    """קטעים של 18-28 שניות, חתוכים בנקודה השקטה ביותר (לא באמצע מילה)."""
    import numpy as np
    hop = int(.05 * sr)
    i = 0
    while len(x) - i > high * sr:
        a, b = i + low * sr, i + high * sr
        e = [float((x[k:k + 5 * hop] ** 2).mean()) for k in range(a, b - 5 * hop, hop)]
        cut = a + int(np.argmin(e)) * hop + 2 * hop
        yield x[i:cut]
        i = cut
    yield x[i:]
