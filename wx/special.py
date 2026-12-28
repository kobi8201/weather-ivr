# -*- coding: utf-8 -*-
"""ימים מיוחדים (חגים, צומות) שנאמרים ליד שם היום. התאריכים מ-Hebcal (לוח ארץ ישראל)."""
from .util import http_get_json

# תחילת השם ב-Hebcal -> איך אומרים בקו. מה שלא כאן (ימי חול, ימים לאומיים) לא נאמר.
NAMES = [
    ("Ta’anit Esther", "צוֹם תַּעֲנִית אֶסְתֵּר"),
    ("Ta’anit Bechorot", "תַּעֲנִית בְּכוֹרוֹת"),
    ("Tzom Gedaliah", "צוֹם גְּדַלְיָה"),
    ("Asara B’Tevet", "צוֹם עֲשָׂרָה בְּטֵבֵת"),
    ("Tzom Tammuz", "צוֹם שִׁבְעָה עָשָׂר בְּתַמּוּז"),
    ("Erev Tish’a B’Av", ""),
    ("Tish’a B’Av", "צוֹם תִּשְׁעָה בְּאָב"),
    ("Erev Purim", ""),
    ("Purim Katan", "פּוּרִים קָטָן"),
    ("Shushan Purim Katan", "שׁוּשַׁן פּוּרִים קָטָן"),
    ("Shushan Purim", "שׁוּשַׁן פּוּרִים"),
    ("Purim", "פּוּרִים דִּפְרָזִים"),
    ("Tu BiShvat", "חֲמִשָּׁה עָשָׂר בִּשְׁבָט"),
    ("Pesach Sheni", "פֶּסַח שֵׁנִי"),
    ("Lag BaOmer", "לַ\u05f4ג בָּעוֹמֶר"),
    ("Tu B’Av", "חֲמִשָּׁה עָשָׂר בְּאָב"),
    ("Erev Pesach", "עֶרֶב פֶּסַח"),
    ("Erev Shavuot", "עֶרֶב חַג הַשָּׁבוּעוֹת"),
    ("Erev Rosh Hashana", "עֶרֶב רֹאשׁ הַשָּׁנָה"),
    ("Erev Yom Kippur", "עֶרֶב יוֹם הַכִּפּוּרִים"),
    ("Erev Sukkot", "עֶרֶב חַג הַסֻּכּוֹת"),
    ("Rosh Hashana LaBehemot", ""),
    ("Rosh Hashana", "רֹאשׁ הַשָּׁנָה"),
    ("Yom Kippur", "יוֹם הַכִּפּוּרִים"),
    ("Shmini Atzeret", "שְׁמִינִי עֲצֶרֶת"),
    ("Shavuot", "חַג הַשָּׁבוּעוֹת"),
]


MONTHS = {
    "Sh’vat": "שְׁבָט", "Adar": "אֲדָר", "Adar I": "אֲדָר רִאשׁוֹן", "Adar II": "אֲדָר שֵׁנִי",
    "Nisan": "נִיסָן", "Iyyar": "אִיָּר", "Sivan": "סִיוָן", "Tamuz": "תַּמּוּז", "Av": "אָב",
    "Elul": "אֱלוּל", "Cheshvan": "חֶשְׁוָן", "Kislev": "כִּסְלֵו", "Tevet": "טֵבֵת",
}


def spoken(title):
    """השם לאמירה, או '' אם זה לא יום שמציינים."""
    if title.startswith("Rosh Chodesh "):
        month = MONTHS.get(title[len("Rosh Chodesh "):])
        return f"רֹאשׁ חֹדֶשׁ {month}" if month else "רֹאשׁ חֹדֶשׁ"
    if title.startswith("Chanukah"):
        # "n Candles" = ערב הדלקה; ביום עצמו זה היום ה-(n-1), ולכן הנר הראשון עוד לא חנוכה
        return "" if "1 Candle" in title else "חַג הַחֲנוּכָּה"
    if "Hoshana Raba" in title:
        return "הוֹשַׁעְנָא רַבָּה"
    if "CH’’M" in title:
        return "חֹל הַמּוֹעֵד " + ("פֶּסַח" if title.startswith("Pesach") else "סֻכּוֹת")
    if title.startswith("Pesach VII"):
        return "שְׁבִיעִי שֶׁל פֶּסַח"
    if title.startswith("Pesach I") and not title.startswith("Pesach II"):
        return "חַג הַפֶּסַח"
    if title.startswith("Sukkot I") and not title.startswith("Sukkot II"):
        return "חַג הַסֻּכּוֹת"
    for key, name in NAMES:
        if title.startswith(key):
            return name
    return ""


def fetch_special_days(years):
    """{'2027-03-23': 'פורים דפרזים', ...}"""
    out = {}
    for y in years:
        data = http_get_json("https://www.hebcal.com/hebcal", {
            "v": 1, "cfg": "json", "maj": "on", "min": "on", "mf": "on", "i": "on", "year": y,
            "c": "off", "s": "off", "mod": "off", "nx": "on", "ss": "off",
        }, tries=3)
        for it in data.get("items", []):
            name = spoken(it.get("title", ""))
            if name:
                day = it["date"][:10]
                if name not in out.get(day, ""):
                    out[day] = f"{out[day]}, {name}" if day in out else name
    return out
