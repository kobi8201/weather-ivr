# -*- coding: utf-8 -*-
"""התאמות הגייה אחרונות, ממש לפני ההקראה (אחרי הניקוד והבדיקות).

מנוע הקול של מיקרוסופט לא תמיד מכבד ניקוד, ולכן למילים בעייתיות קובעים כאן את הניסוח
שנבחר בשמיעה (בדיקת הגייה מ-11.12.2026). להוספת מילה: מוסיפים כלל כאן, לא בטקסטים.
"""
import re

NIKUD_RE = re.compile("[֑-ׇ]")
WORD_RE = re.compile("[א-ת֑-ׇ]+")

# "כל" ("לְכָל הָאָרֶץ" נשמע "lehal") -> כֹּל, כולל אותיות שימוש: לְכֹּל, בְּכֹּל, וְכֹּל
KOL_RE = re.compile("^[ובלמשהכ]{0,2}כל$")
# "דקות" ("dakevot") -> כתיב רגיל בלי ניקוד
DAKOT_RE = re.compile("^[ובלמשה]{0,2}דקות$")
# ביטויים שלמים: הגייה שנבחרה
PHRASES = {
    "אַקְלִימוֹס": "אַקְלִימוּס",            # aklimus ולא aklimos
    "שְׁבַע עֶשְׂרֵה": "שְׁבַעֶשְׂרֵה",      # shvaesre ולא shevaesre
}


# מילים שהקול קורא נכון רק בלי ניקוד (נבדק מילה-מילה בזיהוי דיבור, 11.12.2026): הניקוד שלנו מבלבל את המנוע
# (למשל דַּקּוֹת נשמע "dakevot", בְּאַשְׁדּוֹד נשמע "bahashdavot"). הכתיב נשאר בלי ניקוד.
PLAIN_WORDS = {
    "בְּאַשְׁדּוֹד",
    "בְּקִרְיַת",
    "גַּת",
    "דַּקּוֹת",
    "דָּן",
    "הַקִּישׁוּ",
    "הַקָּנָדִי",
    "הַקָּרוֹב",
    "הַקּוֹדֵם",
    "הַתַּחֲזִית",
    "וְהֲכִי",
    "וּבְאַשְׁדּוֹד",
    "וּבִבְנֵי",
    "וּבַגּוֹלָן",
    "לְחוֹבְבֵי",
    "לְעִדְכּוּנִים",
    "לְעוּמַּת",
    "לַתַּחֲזִית",
    "מַרְגִּישׁ",
    "נָעָה",
    "עֲדַיִן",
}


def _letters(word):
    out = []
    for ch in word:
        if NIKUD_RE.match(ch) and out:
            out[-1][1] += ch
        else:
            out.append([ch, ""])
    return out


def _fix_word(m):
    word = m.group(0)
    bare = NIKUD_RE.sub("", word)
    if word in PLAIN_WORDS:
        return bare
    if DAKOT_RE.match(bare):
        return bare
    if KOL_RE.match(bare):
        L = _letters(word)
        L[-2][1] = "ֹּ"
        L[-1][1] = ""
        return "".join(c + k for c, k in L)
    return word


def pronounce(text):
    for old, new in PHRASES.items():
        text = text.replace(old, new)
    return WORD_RE.sub(_fix_word, text)
