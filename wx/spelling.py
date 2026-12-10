# -*- coding: utf-8 -*-
"""כתיב מלא לפני הקראה.

מנוע הקול של מיקרוסופט קורא עברית בעיקר לפי האותיות, ולא תמיד לפי הניקוד.
מילה בכתיב חסר (בֹּקֶר, רֹב, מְעֻנָּן, סִכּוּי) תלויה כולה בניקוד, ולכן עלולה להיקרא לא נכון.
כאן מוסיפים את אמות הקריאה (ו' וי') ומשאירים את הניקוד, כך שהמילה נקראת נכון בכל מקרה:
  קֻבּוּץ  -> שׁוּרוּק:   מְעֻנָּן  -> מְעוּנָּן
  חוֹלָם חָסֵר -> חוֹלָם מָלֵא: הַבֹּקֶר -> הַבּוֹקֶר   (חוץ מ-לֹא, כֹּל)
  חִירִיק חָסֵר -> עם יו"ד, לפי רשימת מילים: סִכּוּי -> סִיכּוּי, יִתָּכֵן -> יִיתָּכֵן
"""
import re

NIKUD_RE = re.compile("[֑-ׇ]")
WORD_RE = re.compile("[א-ת֑-ׇ]+")
HOLAM, KUBUTZ = "ֹ", "ֻ"
KEEP_HOLAM = {"לא", "כל"}

# בסיס בלי ניקוד -> אחרי איזו אות (מיקום בבסיס) מוסיפים י'
YOD_AFTER = {
    "סכוי": 0, "סכוים": 0, "קצור": 0, "סכום": 0, "נתוח": 0, "שנוי": 0, "שנויים": 0,
    "יתכן": 0, "יתכנו": 0, "אתכם": 0, "אתנו": 0,
    "חמשה": 1, "חמשים": 1, "ששה": 0, "ששים": 0, "ששי": 0,
    "צהרים": 3,
}


def _letters(word):
    """[(אות, סימני הניקוד שלה)]"""
    out = []
    for ch in word:
        if NIKUD_RE.match(ch) and out:
            out[-1][1] += ch
        else:
            out.append([ch, ""])
    return out


def _bare(word):
    return NIKUD_RE.sub("", word)


def full_word(word):
    bare = _bare(word)
    if bare in KEEP_HOLAM or len(bare) < 2:
        return word
    L = _letters(word)
    # חיריק חסר: לפי רשימה, בכל מקום במילה (גם אחרי אותיות שימוש)
    for stem in sorted(YOD_AFTER, key=len, reverse=True):
        i = bare.find(stem)
        if i >= 0:
            k = i + YOD_AFTER[stem]
            if k + 1 < len(L) and L[k + 1][0] != "י":
                L.insert(k + 1, ["י", ""])
            break
    out = []
    for n, (ch, marks) in enumerate(L):
        if KUBUTZ in marks:
            out.append([ch, marks.replace(KUBUTZ, "")])
            out.append(["ו", "ּ"])  # שׁוּרוּק
        elif HOLAM in marks and ch != "ו":
            out.append([ch, marks.replace(HOLAM, "")])
            out.append(["ו", HOLAM])
        else:
            out.append([ch, marks])
    return "".join(c + m for c, m in out)


def full_spelling(text):
    return WORD_RE.sub(lambda m: full_word(m.group(0)), text)
