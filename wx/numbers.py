# -*- coding: utf-8 -*-
"""הופך ספרות למילים מנוקדות, במין הנכון, כדי שהקול לא יטעה בהקראה.

המין נקבע לפי יחידת המידה הקרובה באותו משפט:
  מַעֲלוֹת, דַּקּוֹת, שָׁעָה -> נקבה   |   מִילִימֶטֶר, אָחוּז, קִילוֹמֶטֶר -> זכר
בלי יחידה (טמפרטורות ברשימה, מקשים בתפריט, שעון) -> נקבה.
"""
import re

FEM = ["אֶפֶס", "אַחַת", "שְׁתַּיִם", "שָׁלוֹשׁ", "אַרְבַּע", "חָמֵשׁ", "שֵׁשׁ", "שֶׁבַע", "שְׁמוֹנֶה", "תֵּשַׁע", "עֶשֶׂר"]
MASC = ["אֶפֶס", "אֶחָד", "שְׁנַיִם", "שְׁלוֹשָׁה", "אַרְבָּעָה", "חֲמִשָּׁה", "שִׁשָּׁה", "שִׁבְעָה", "שְׁמוֹנָה", "תִּשְׁעָה",
        "עֲשָׂרָה"]
FEM_TEENS = ["", "אַחַת עֶשְׂרֵה", "שְׁתֵּים עֶשְׂרֵה", "שְׁלוֹשׁ עֶשְׂרֵה", "אַרְבַּע עֶשְׂרֵה", "חֲמֵשׁ עֶשְׂרֵה",
             "שֵׁשׁ עֶשְׂרֵה", "שְׁבַע עֶשְׂרֵה", "שְׁמוֹנֶה עֶשְׂרֵה", "תְּשַׁע עֶשְׂרֵה"]
MASC_TEENS = ["", "אַחַד עָשָׂר", "שְׁנֵים עָשָׂר", "שְׁלוֹשָׁה עָשָׂר", "אַרְבָּעָה עָשָׂר", "חֲמִשָּׁה עָשָׂר",
              "שִׁשָּׁה עָשָׂר", "שִׁבְעָה עָשָׂר", "שְׁמוֹנָה עָשָׂר", "תִּשְׁעָה עָשָׂר"]
TENS = ["", "", "עֶשְׂרִים", "שְׁלוֹשִׁים", "אַרְבָּעִים", "חֲמִשִּׁים", "שִׁשִּׁים", "שִׁבְעִים", "שְׁמוֹנִים", "תִּשְׁעִים"]
HUNDREDS = ["", "מֵאָה", "מָאתַיִם", "שְׁלוֹשׁ מֵאוֹת", "אַרְבַּע מֵאוֹת", "חֲמֵשׁ מֵאוֹת", "שֵׁשׁ מֵאוֹת",
            "שְׁבַע מֵאוֹת", "שְׁמוֹנֶה מֵאוֹת", "תְּשַׁע מֵאוֹת"]

FEM_UNITS = ("מַעֲלוֹת", "מַעֲלָה", "דַּקּוֹת", "דַּקָּה")
MASC_UNITS = ("מִילִימֶטֶר", "אָחוּז", "קִילוֹמֶטֶר", "מֶטֶר", "הֶקְטוֹפַּסְקָל", "מוֹדֶלִים", "תַּרְחִישִׁים", "יָמִים")
NIKUD = "֑-ׇ"


def _soften(w):
    """אחרי אות שימוש הדגש הקל נופל: וְתִשְׁעָה (ולא וְתִּשְׁעָה), לְתֵשַׁע"""
    if w and w[0] in "בגדכפת" and "ּ" in w[1:3]:
        k = w.index("ּ", 1)
        return w[:k] + w[k + 1:]
    return w


def _vav(word):
    """ו' החיבור: וְאַחַת, וּשְׁתַּיִם, וַחֲמִשָּׁה"""
    word = _soften(word)
    if len(word) > 1 and word[1] == "ְ":
        return "וּ" + word
    if len(word) > 1 and word[1] == "ֲ":
        return "וַ" + word
    return "וְ" + word


def words(n, fem=True):
    if n < 0:
        return "מִינוּס " + words(-n, fem)
    if n <= 10:
        return (FEM if fem else MASC)[n]
    if n < 20:
        return (FEM_TEENS if fem else MASC_TEENS)[n - 10]
    if n < 100:
        t, u = divmod(n, 10)
        return TENS[t] + ("" if u == 0 else " " + _vav((FEM if fem else MASC)[u]))
    if n < 1000:
        h, rest = divmod(n, 100)
        if rest == 0:
            return HUNDREDS[h]
        r = words(rest, fem)
        if rest < 20 or rest % 10 == 0:
            return HUNDREDS[h] + " " + _vav(r)
        return HUNDREDS[h] + " " + r
    if n < 3000:
        t, rest = divmod(n, 1000)
        base = "אֶלֶף" if t == 1 else "אַלְפַּיִם"
        if rest == 0:
            return base
        r = words(rest, fem)
        if rest % 100 == 0 or (rest < 100 and (rest < 20 or rest % 10 == 0)):
            return base + " " + _vav(r)
        return base + " " + r
    return str(n)


TOKEN = re.compile(rf"(?<![\d/:])([א-ת][{NIKUD}]*)?(\d+)(?![\d/:])")


def _gender_at(sentence, pos):
    after = [(sentence.find(u, pos), True) for u in FEM_UNITS] + \
            [(sentence.find(u, pos), False) for u in MASC_UNITS]
    after = [(i, g) for i, g in after if i >= 0]
    if after:
        return min(after)[1]
    before = [(sentence.rfind(u, 0, pos), True) for u in FEM_UNITS] + \
             [(sentence.rfind(u, 0, pos), False) for u in MASC_UNITS]
    before = [(i, g) for i, g in before if i >= 0]
    if before:
        return max(before)[1]
    return True


def _spell_sentence(s):
    def rep(m):
        prefix, n = m.group(1) or "", int(m.group(2))
        fem = _gender_at(s, m.end())
        w = words(n, fem)
        nxt = s[m.end():m.end() + 14].lstrip()
        if n == 2 and nxt.startswith(FEM_UNITS + MASC_UNITS):
            w = "שְׁתֵּי" if fem else "שְׁנֵי"
        return _attach(prefix, w)

    return TOKEN.sub(rep, s)


def _attach(prefix, w):
    """מצמיד אות שימוש (וְ לְ בְּ מִ) למילה ומתקן את הניקוד: וַחֲמִשִּׁים, לִשְׁמוֹנָה, וּשְׁתַּיִם"""
    if not prefix:
        return w
    letter = prefix[0]
    if letter != "מ":  # אחרי מִ הדגש נשאר: מִתֵּשַׁע. אחרי וְ לְ בְּ הוא נופל: לְתִשְׁעָה
        w = _soften(w)
    second = w[1] if len(w) > 1 else ""
    if letter == "מ":
        return "מִ" + w if second not in "ֱֲ" else "מֵ" + w
    if second == "ְ":  # המילה מתחילה בשווא
        return ("וּ" if letter == "ו" else letter + "ִ") + w
    if second == "ֲ":  # חטף פתח
        return letter + "ַ" + w
    if second == "ֱ":  # חטף סגול
        return letter + "ֶ" + w
    if letter == "ו" and w[0] in "במפ":
        return "וּ" + w
    return letter + "ְ" + w


def spell_numbers(text):
    parts = re.split(r"(?<=[.!?\n])", text)
    return "".join(_spell_sentence(p) for p in parts)
