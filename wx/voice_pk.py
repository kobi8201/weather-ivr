# -*- coding: utf-8 -*-
"""מנוע הקול Phonikud: הניקוד שלנו + הטעמה ושווא נע מפורשים -> פונמות -> קול (Piper).

למה: מנוע הקול של מיקרוסופט מנקד ומטעים בעצמו ומתעלם מסימני הטעמה, ולכן אי אפשר לתקן בו
מלעיל/מלרע. כאן כל מילה נקראת בדיוק לפי מה שקובעים:
  * הטעמה: ברירת המחדל מלרע. מילות מלעיל מסומנות לפי הטבלה MILEL (עם אותיות שימוש: בַּבֹּ֫קֶר, הָאָ֫רֶץ).
  * שווא נע: אותיות שימוש (בְּ כְּ לְ וְ), אותיות ילמנ"ר בתחילת מילה, ולפני גרונית: בְּיוֹם -> beyom.
  * קמץ קטן: כֹּל, צׇהֳרַיִם.
  * OVERRIDES: מילה שלמה -> קלט מתוקן (ניקוד עם סימנים) או תעתיק פונטי בסוגריים מרובעים.
בדיקה: python -m wx.voice_pk  מדפיס את התעתיק של כל מילה בטקסטים האחרונים.
"""
import os
import re

HATAMA = "֫"   # סימן הטעמה של Phonikud
METEG = "ֽ"    # שווא נע
SHVA, KAMATZ, KKATAN, HOLAM = "ְ", "ָ", "ׇ", "ֹ"
SEGOL, PATAH, TSERE, HIRIQ, DAGESH = "ֶ", "ַ", "ֵ", "ִ", "ּ"
NIKUD_RE = re.compile("[֑-ׇ]")
WORD_RE = re.compile("[א-ת֑-ׇ|]+")
VOWELS = set("ְֱֲֳִֵֶַָׇֹֻ")

PREFIX_LETTERS = "והבלמכש"
SHVA_PREFIX = "בכלו"          # בְּ כְּ לְ וְ - אות שימוש עם שווא נע
SHORT_STEMS = {"כל"}           # בסיסים של שתי אותיות שבאים אחרי אות שימוש
SONORANTS = "ילמנר"
GUTTURALS = "אהעח"

# מלעיל: בסיס (בלי ניקוד, בלי אותיות שימוש) -> (מיקום האות המוטעמת בבסיס, ניקוד נדרש באות או None)
MILEL = {
    "גשם": (0, None), "ערב": (0, None), "עשר": (0, SEGOL), "שבע": (0, SEGOL), "תשע": (0, TSERE),
    "ארבע": (0, None), "אפס": (0, None), "מזג": (0, None), "ארץ": (0, None), "בקר": (0, None),
    "בוקר": (0, None), "לילה": (0, None), "חיפה": (0, None), "חדר": (0, SEGOL), "פתח": (0, None),
    "שמש": (0, None), "ערך": (0, None), "נגב": (0, None), "אלף": (0, None), "מטר": (0, None),
    "רגע": (0, None), "כרגע": (1, None), "קודש": (0, None), "חדש": (0, HOLAM),
    "צהרים": (2, None), "צהריים": (2, None), "ירושלים": (4, None), "שתים": (1, PATAH), "שתיים": (1, PATAH),
    "שנים": (1, PATAH), "שניים": (1, PATAH), "אלפים": (2, None), "מאתים": (2, None), "עדין": (1, None),
    "עדיין": (1, None), "מילימטר": (4, None), "קילומטר": (4, None), "מלאכי": (2, None),
    "טמפרטורה": (4, None), "טמפרטורות": (4, None), "אטמוספרה": (5, None), "הקטופסקל": (4, None),
    "ברומטרי": (3, None), "אנסמבל": (2, None), "קנדי": (1, None), "אירופי": (2, None),
    "בריטי": (1, None), "גרמני": (2, None), "אנרגיה": (1, None),
    # שׁוּרוּק לפני פתח גנובה: הַשָּׁב֫וּעַ, ר֫וּחַ
    "שבוע": (2, None), "רוח": (1, None),
}
# קמץ קטן (נהגה o): בסיס -> מיקום האות
KAMATZ_KATAN = {"כל": 0, "צהרים": 0, "צהריים": 0, "חרפי": 0}
# החלפת מילה שלמה (אחרי הסרת ניקוד) -> קלט ל-Phonikud
OVERRIDES = {
    "אקלימוס": "אַקְלִימוּס",
}


def _letters(word):
    out = []
    for ch in word:
        if NIKUD_RE.match(ch) and out:
            out[-1][1] += ch
        else:
            out.append([ch, ""])
    return out


def _split_prefix(bare, table):
    """מחפש בסיס מהטבלה אחרי 0-3 אותיות שימוש. מחזיר (אורך הקידומת, בסיס) או None."""
    for k in range(0, 4):
        if k and not all(c in PREFIX_LETTERS for c in bare[:k]):
            break
        if bare[k:] in table:
            return k, bare[k:]
    return None


def _vocal_shva_at(L, i, after_prefix):
    """האם השווא באות i נע. after_prefix: האות באה מיד אחרי אות שימוש בתנועה."""
    ch = L[i][0]
    nxt = L[i + 1][0] if i + 1 < len(L) else ""
    rest = "".join(c for c, _ in L[i + 1:])
    if not after_prefix and i == 0 and ch in SHVA_PREFIX and (len(rest) >= 3 or rest in SHORT_STEMS):
        return True
    return ch in SONORANTS or nxt in GUTTURALS or nxt == ch


def prep_word(word):
    bare = NIKUD_RE.sub("", word)
    if bare in OVERRIDES:
        word = OVERRIDES[bare]
        if word.startswith("["):
            return word
    L = _letters(word)
    if len(L) < 2:
        return word
    # שווא נע בתחילת מילה
    if SHVA in L[0][1] and METEG not in L[0][1] and _vocal_shva_at(L, 0, False):
        L[0][1] += METEG
    # שווא נע אחרי ה' הידיעה (הַנְּמוּכָה, מֵהָרְשִׁימָה) או אחרי בַּ/לַ/כַּ עם דגש (בַּיְּמָמָה)
    for p in range(0, min(3, len(L) - 2)):
        ch, mk = L[p]
        if not all(c in PREFIX_LETTERS for c, _ in L[:p + 1]):
            break
        article = ch == "ה" and (PATAH in mk or KAMATZ in mk)
        merged = ch in "בלכ" and (PATAH in mk or KAMATZ in mk) and DAGESH in L[p + 1][1]
        if (article or merged) and SHVA in L[p + 1][1] and METEG not in L[p + 1][1]:
            # לפני ר' וגרוניות ה' הידיעה בקמץ (הָרְשִׁימָה); הַ בפתח שם היא ה' השורש (לְהַרְשָׁמָה)
            if (article and KAMATZ in mk and L[p + 1][0] in "ר" + GUTTURALS) or DAGESH in L[p + 1][1]:
                if _vocal_shva_at(L, p + 1, True):
                    L[p + 1][1] += METEG
            break
    # שווא באמצע מילה לפני אות זהה: לְחוֹבְבֵי -> lexovevey
    for i in range(1, len(L) - 1):
        if SHVA in L[i][1] and METEG not in L[i][1] and L[i + 1][0] == L[i][0]:
            L[i][1] += METEG
    # צירה + י' באמצע מילה נהגית ey: חֵיפָה -> xeyfa, בֵּית -> beyt, מֵירוֹן -> meyron (בלי זה Phonikud קורא e)
    for i in range(len(L) - 2):
        if _split_prefix(bare, {"שתים": 0, "שנים": 0}):  # שְׁתֵּים, שְׁנֵים נשארים shtem, shnem
            break
        if TSERE in L[i][1] and L[i + 1][0] == "י" and not any(v in L[i + 1][1] for v in VOWELS):
            L[i + 1][1] += SHVA
    # קמץ קטן
    hit = _split_prefix(bare, KAMATZ_KATAN)
    if hit:
        k, stem = hit
        j = k + KAMATZ_KATAN[stem]
        if j < len(L) and KAMATZ in L[j][1]:
            L[j][1] = L[j][1].replace(KAMATZ, HOLAM if stem == "כל" else KKATAN)
    # מלעיל
    hit = _split_prefix(bare, MILEL)
    if hit:
        k, stem = hit
        idx, need = MILEL[stem]
        j = k + idx
        if j < len(L) and (need is None or need in L[j][1]) and HATAMA not in "".join(m for _, m in L):
            L[j][1] += HATAMA
    return "".join(c + m for c, m in L)


def prep_text(text):
    return WORD_RE.sub(lambda m: prep_word(m.group(0)), text)


# ---------------------------------------------------------------- קול
_cache = {}


def _models(voice):
    if voice not in _cache:
        from huggingface_hub import hf_hub_download
        from piper_onnx import Piper
        repo = "thewh1teagle/phonikud-tts-checkpoints"
        _cache[voice] = Piper(hf_hub_download(repo, f"{voice}.onnx"), hf_hub_download(repo, "model.config.json"))
    return _cache[voice]


def phonemes(text):
    from phonikud import phonemize
    return [phonemize(prep_text(line)) for line in text.split("\n") if line.strip()]


def synth(text, path, voice="michael", pause=0.35):
    """text מנוקד -> קובץ שמע. path בלי סיומת. מחזיר את נתיב הקובץ (mp3 אם יש ffmpeg, אחרת wav)."""
    import shutil
    import subprocess
    import numpy as np
    import soundfile as sf
    piper = _models(voice)
    parts, sr = [], 22050
    ph = phonemes(text)
    for line in ph:
        samples, sr = piper.create(line, is_phonemes=True)
        parts.append(samples)
        parts.append(np.zeros(int(sr * pause), dtype=samples.dtype))
    wav = path + ".wav"
    sf.write(wav, np.concatenate(parts), sr, subtype="PCM_16")
    out = wav
    if shutil.which("ffmpeg"):
        mp3 = path + ".mp3"
        r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", wav, "-b:a", "64k", mp3], capture_output=True)
        if r.returncode == 0 and os.path.exists(mp3):
            out = mp3
    if os.path.getsize(out) < 2000:
        raise RuntimeError("קובץ קול קטן מדי")
    return out


if __name__ == "__main__":
    import sys
    from phonikud import phonemize
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    src = sys.argv[1] if len(sys.argv) > 1 else os.path.join(here, "output", "last_update.txt")
    txt = open(src, encoding="utf-8").read()
    for w in sorted(set(WORD_RE.findall(txt)), key=lambda w: NIKUD_RE.sub("", w)):
        if NIKUD_RE.search(w):
            print(w, phonemize(prep_word(w)))
