# -*- coding: utf-8 -*-
"""נוסח המהדורה היומית ("פינת מזג האוויר") - לפי התבנית שאושרה ב-27/12/2026.

build(...) מחזיר טקסט בכתיב תקני. tts_text() מוסיף תיקוני הגייה לקול בלבד.
"""
import json
import math
import os
import re
from datetime import date, datetime, timedelta

from .data import FORECAST
from .util import leil, special, heb_day, http_get_json, warn

REGIONS = [("בירושלים", 31.77, 35.21), ("במרכז", 32.08, 34.78),
           ("בצפון", 32.97, 35.50), ("בדרום", 31.25, 34.79)]
KINNERET_URL = "https://data.gov.il/api/3/action/datastore_search"
KINNERET_ID = "2de7b543-e13d-4e7e-b4c8-56071bc4d3c8"
KINNERET_LOW_RED = -213.0

DAY_NAMES = ["ראשון", "שני", "שלישי", "רביעי", "חמישי", "שישי", "שבת"]

# מספרים בנקבה (מעלות)
F_UNITS = ["אֶפֶס", "אַחַת", "שְׁתַּיִם", "שָׁלוֹשׁ", "אַרְבַּע", "חָמֵשׁ", "שֵׁשׁ", "שֶׁבַע", "שְׁמוֹנֶה", "תֵּשַׁע", "עֶשֶׂר"]
F_TEENS = ["עֶשְׂרֵה", "אַחַת עֶשְׂרֵה", "שְׁתֵּים עֶשְׂרֵה", "שְׁלוֹשׁ עֶשְׂרֵה", "אַרְבַּע עֶשְׂרֵה", "חֲמֵשׁ עֶשְׂרֵה",
           "שֵׁשׁ עֶשְׂרֵה", "שְׁבַע עֶשְׂרֵה", "שְׁמוֹנֶה עֶשְׂרֵה", "תְּשַׁע עֶשְׂרֵה"]
# מספרים בזכר (סנטימטרים)
M_UNITS = ["אֶפֶס", "אֶחָד", "שְׁנַיִם", "שְׁלוֹשָׁה", "אַרְבָּעָה", "חֲמִשָּׁה", "שִׁשָּׁה", "שִׁבְעָה", "שְׁמוֹנָה", "תִּשְׁעָה", "עֲשָׂרָה"]
M_TEENS = ["", "אַחַד עָשָׂר", "שְׁנֵים עָשָׂר", "שְׁלוֹשָׁה עָשָׂר", "אַרְבָּעָה עָשָׂר", "חֲמִשָּׁה עָשָׂר",
           "שִׁשָּׁה עָשָׂר", "שִׁבְעָה עָשָׂר", "שְׁמוֹנָה עָשָׂר", "תִּשְׁעָה עָשָׂר"]
TENS = ["", "", "עֶשְׂרִים", "שְׁלוֹשִׁים", "אַרְבָּעִים", "חֲמִישִּׁים", "שִׁשִּׁים", "שִׁבְעִים", "שְׁמוֹנִים", "תִּשְׁעִים"]


def num(n, male=False):
    if n < 0:
        return "מינוס " + num(-n, male)
    units, teens = (M_UNITS, M_TEENS) if male else (F_UNITS, F_TEENS)
    if n <= 10:
        return units[n]
    if n < 20:
        return teens[n - 10]
    if n < 100:
        t, u = divmod(n, 10)
        if not u:
            return TENS[t]
        word = units[u]
        return f"{TENS[t]} {prefix('ו', word)}"
    if n < 200:
        rest = n - 100
        return "מֵאָה" + (" וְ" + num(rest, male) if rest else "")
    return str(n)


def prefix(letter, word):
    """אות שימוש מנוקדת לפני מילה מנוקדת: לפני שווא - וּ / בִּ / לִ, אחרת בשווא."""
    if word[1:3].find("\u05b0") >= 0:
        return ("וּ" if letter == "ו" else letter + "\u05b4" + ("\u05bc" if letter == "ב" else "")) + word
    return letter + "\u05b0" + ("\u05bc" if letter == "ב" else "") + word


def rnd(x):
    return int(math.floor(x + 0.5))


VARIETY = False  # המשתמש ביקש להיצמד למילים שאישר (הראשונה בכל רשימה)


def pick(options, today, salt=0):
    """ניסוח שמתחלף מיום ליום - אותו מבנה ואותה משמעות, בלי לחזור על אותן מילים."""
    return options[(today.toordinal() + salt) % len(options)] if VARIETY else options[0]


TONIGHT = ["הלילה", "ובלילה הקרוב", "נתחיל בלילה הקרוב", "ומה צפוי הלילה"]
AVERAGE = ["הטמפרטורה הממוצעת", "ובטמפרטורות, בממוצע", "הטמפרטורות בממוצע", "ומבחינת הטמפרטורה"]
WINDY = ["רוחות חזקות.", "ינשבו רוחות חזקות.", "צפויות רוחות חזקות."]
VERY_WINDY = ["רוחות חזקות מאוד, כדאי לחזק חפצים במרפסות.", "רוחות עזות, כדאי לאבטח חפצים במרפסות.",
              "רוחות חזקות מאוד, שימו לב לחפצים במרפסות."]
COLDER = ["מתקרר באופן ניכר.", "התקררות מורגשת.", "הטמפרטורות צונחות."]
WARMER = ["מתחמם.", "עלייה בטמפרטורות.", "נעשה חמים יותר."]
COLD_MORNING = ["בוקר קר", "בבוקר קר", "שעות בוקר קרות"]
DRESS = ["לִבְשׁוּ חם.", "כדאי להתלבש חם.", "הלבישו את הילדים היטב."]
CALM = ["{feel} ויבש, נוח לסידורים בחוץ.", "בלי שינוי של ממש.", "יבש ויציב.", "ממשיך {feel} ויבש.",
        "יום נוח ויבש.", "מזג אוויר רגוע."]
CLOSE_WEEKDAY = ["ערב טוב ובשורות טובות.", "ערב טוב, ובשורות משמחות.", "שיהיה ערב טוב ובשורות טובות."]
CLOSE_MOTZASH = ["שבוע טוב ובשורות טובות.", "שבוע טוב ומבורך.", "שיהיה שבוע טוב ובשורות טובות."]


# משפטים ברוח תורנית - מדי פעם בלבד, ולכל היותר אחד במהדורה
TURN = ["מְשַׁנֶּה עִתִּים וּמַחֲלִיף אֶת הַזְּמַנִּים."]
RAIN = ["אָמְרוּ חֲכָמִים: גָּדוֹל יוֹם הַגְּשָׁמִים מִתְּחִיַּת הַמֵּתִים.", "וְנָתַתִּי גִשְׁמֵיכֶם בְּעִתָּם."]


def quote_for(vals, prev, today):
    """משפט ליום של מעבר חד (חם-קר) או של גשם גדול; None ברוב הימים."""
    if today.toordinal() % 2:
        return None
    wet = sum(v["mm"] >= 5 for v in vals)
    if wet >= 2 or max(v["mm"] for v in vals) >= 20:
        return pick(RAIN, today, today.day // 2)
    change = sum(v["avg"] - p["avg"] for v, p in zip(vals, prev)) / 4
    if abs(change) >= 3:
        return pick(TURN, today)
    return None


def spoken_numbers(text):
    """כל המספרים בטקסט לפי הסדר: (ערך, זכר?). לבדיקת ההקלטה."""
    table = {}
    for v in range(199, -1, -1):
        for male in (True, False):
            for w in {num(v, male), prefix("ל", num(v, male)), prefix("ב", num(v, male))}:
                table[w] = (v, male)
    table["מַעֲלָה אַחַת"] = (1, False)
    rx = re.compile("(?<![א-ת\u05b0-\u05c7])(" + "|".join(re.escape(w) for w in sorted(table, key=len, reverse=True))
                    + ")(?![א-ת\u05b0-\u05c7])")
    return [table[m.group(1)] for m in rx.finditer(text)]


def tts_text(text):
    """תיקוני הגייה לקול Gemini שהמשתמש אישר - לא לתצוגה."""
    for letter, sound in LETTERS_TTS.items():
        text = text.replace(letter, sound)
    parts = []
    for p in text.split("\n\n"):
        if p.startswith(("בשורה חשובה", "שימו לב")):  # ההפסקות שהיו בהקלטה המאושרת
            p = f"<short pause> {p} <short pause>"
        parts.append(p)
    return "\n\n".join(parts).replace("עֶשְׂרֵה", "עֶשְׂרֵא").replace("עֶשְׂרִים", "עֶסְרִים").replace("הביטחוני", "הַבִּיטְכוֹנִי")


def fetch():
    data = http_get_json(FORECAST, {
        "latitude": ",".join(str(r[1]) for r in REGIONS),
        "longitude": ",".join(str(r[2]) for r in REGIONS),
        "timezone": "Asia/Jerusalem", "past_days": 7, "forecast_days": 9,
        "daily": "temperature_2m_max,temperature_2m_min,precipitation_sum,precipitation_probability_max,"
                 "wind_gusts_10m_max,sunset",
        "hourly": "temperature_2m,precipitation,cloud_cover",
    })
    if len(data) != len(REGIONS):
        raise RuntimeError("חסרים אזורים בתחזית")
    return data


def fetch_kinneret(today):
    """(תאריך, מפלס) מהמאגר הרשמי של רשות המים, או None אם אין נתון טרי."""
    try:
        rec = http_get_json(KINNERET_URL, {"resource_id": KINNERET_ID, "limit": 5}, tries=3)["result"]["records"]
        best = max(rec, key=lambda r: r["Survey_Date"])
        d = date.fromisoformat(best["Survey_Date"][:10])
        if (today - d).days > 10:
            return None
        return d, float(best["Kinneret_Level"])
    except Exception as e:  # noqa: BLE001
        warn("אין נתון כנרת:", e)
        return None


def _day(data, d):
    out = []
    for loc in data:
        dl = loc["daily"]
        i = dl["time"].index(d.isoformat())
        h = loc["hourly"]
        parts = {}
        for name, a, b in (("night", 0, 6), ("morning", 6, 12), ("noon", 12, 18), ("evening", 18, 24)):
            parts[name] = sum((h["precipitation"][k] or 0) for k, t in enumerate(h["time"])
                              if t.startswith(d.isoformat()) and a <= int(t[11:13]) < b)
        mx, mn = dl["temperature_2m_max"][i], dl["temperature_2m_min"][i]
        if mx is None or mn is None:
            raise RuntimeError(f"חסרה טמפרטורה ל-{d}")
        out.append({"max": mx, "min": mn, "avg": rnd((mx + mn) / 2),
                    "mm": dl["precipitation_sum"][i] or 0, "prob": dl["precipitation_probability_max"][i] or 0,
                    "gust": dl["wind_gusts_10m_max"][i] or 0, "parts": parts})
    return out


def feel(t):
    for limit, word in ((5, "קר מאוד"), (10, "קר"), (17, "קריר"), (22, "נעים"), (26, "חמים"), (31, "חם")):
        if t <= limit:
            return word
    return "חם מאוד"


def _join(names):
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " ו" + names[-1]


def day_parts(vals, prev, n, today):
    """(משמעותי?, רשימת משפטים שימושיים על היום, יום רגוע?). n = מספר היום ברשימה, לגיוון."""
    names = [r[0] for r in REGIONS]
    wet = [names[i] for i, v in enumerate(vals) if v["mm"] >= 1]
    drip = [names[i] for i, v in enumerate(vals) if v["mm"] < 1 and v["prob"] >= 50]
    gust = max(v["gust"] for v in vals)
    mm = max(v["mm"] for v in vals)
    hi = max(v["max"] for v in vals)
    low_i = min(range(4), key=lambda i: vals[i]["min"])
    avg = sum(v["avg"] for v in vals) / 4
    change = avg - sum(v["avg"] for v in prev) / 4 if prev else 0
    big = mm >= 10 or gust >= 65 or hi >= 35 or vals[low_i]["min"] <= 2
    s = []
    if wet:
        parts = {k: sum(v["parts"][k] for v in vals) for k in ("night", "morning", "noon", "evening")}
        first = next((k for k in ("night", "morning", "noon", "evening") if parts[k] >= 0.5), None)
        when = {"night": "כבר מהלילה", "morning": "מהבוקר", "noon": "מהצהריים", "evening": "בערב"}.get(first, "")
        kind = "גשם חזק" if mm >= 20 else "גשם"
        s.append(f"{kind} {_join(wet)} {when}".strip() + ".")
    elif drip:
        s.append(f"ברוב הארץ יבש, {_join(drip)} ייתכן טפטוף.")
    if gust >= 60:
        s.append(pick(VERY_WINDY if gust >= 75 else WINDY, today, n))
    if hi >= 33:
        s.append("חם מאוד, הקפידו לשתות.")
    if change <= -3:
        s.append(pick(COLDER, today, n))
    elif change >= 3:
        s.append(pick(WARMER, today, n))
    if vals[low_i]["min"] <= 5:
        low = rnd(vals[low_i]["min"])
        s.append(f"{pick(COLD_MORNING, today, n)}, {names[low_i]} יורדים {prefix('ל', num(low))} מַעֲלוֹת, {pick(DRESS, today, n)}")
    calm = not s
    if calm:
        s.append(CALM[n % len(CALM)].format(feel=feel(avg)))
    return big, s[:3], calm


def temps_line(vals, today=None, first=False):
    head = pick(AVERAGE, today) + ": " if first else ""
    deg = "מַעֲלָה אַחַת" if vals[0]["avg"] == 1 else f"{num(vals[0]['avg'])} מַעֲלוֹת"
    return (f"{head}בירושלים {deg}, במרכז {num(vals[1]['avg'])}, "
            f"בצפון {num(vals[2]['avg'])}, ובדרום {num(vals[3]['avg'])}.")


def _shared(group):
    """המשפטים שמשותפים לכל ימי הקבוצה. בימים רגועים הניסוח מתחלף אבל המשמעות אחת - לוקחים את הראשון."""
    if all(g["calm"] for g in group):
        return group[0]["parts"]
    return [p for p in group[0]["parts"] if all(p in g["parts"] for g in group)]


def _same(group, g):
    """האם היום ממשיך את הקבוצה: אותן טמפרטורות בכל האזורים, אותה חשיבות, ולפחות משפט משותף."""
    a = group[0]
    return ([v["avg"] for v in a["vals"]] == [v["avg"] for v in g["vals"]] and a["big"] == g["big"]
            and a["special"] == g["special"] and bool(_shared(group + [g])))


# לשון רבים לימים שנאמרים יחד. הניקוד - שלא יישמע "בָּקָרִים"
PLURAL = [("בוקר קר,", "בְּקָרִים קָרִים,"), ("יום נוח ויבש.", "ימים נוחים ויבשים."), ("מזג אוויר רגוע.", "רגוע.")]


def together(sentence):
    """המשפט המשותף לכמה ימים: "מזג האוויר דומה, בקרים קרים..." (בקשת המשתמש 29/12/2026)."""
    for one, many in PLURAL:
        sentence = sentence.replace(one, many)
    return "מזג האוויר דומה, " + sentence


def day_lines(data, days, now, salt=lambda n: n, tomorrow=False):
    """פסקה לכל יום; ימים רצופים עם אותן טמפרטורות ואותו משפט נאמרים יחד (בקשת המשתמש 29/12/2026)."""
    today, prev, groups = now.date(), _day(data, now.date()), []
    for n, d in enumerate(days):
        vals = _day(data, d)
        big, parts, calm = day_parts(vals, prev, salt(n), today)
        g = {"label": "יום שבת קודש" if heb_day(d) == 6 else f"יום {DAY_NAMES[heb_day(d)]}", "vals": vals,
             "big": big, "parts": parts, "calm": calm, "special": special(d), "quote": quote_for(vals, prev, today)}
        if groups and _same(groups[-1], g):
            groups[-1].append(g)
        else:
            groups.append([g])
        prev = vals
    out, quoted = [], False
    for k, group in enumerate(groups):
        a, shared = group[0], _shared(group)
        label = ("מחר, " if tomorrow and k == 0 else "") + _join([g["label"] for g in group])
        sentence = " ".join(shared) if len(group) == 1 else together(" ".join(shared))
        quote = None if quoted else next((g["quote"] for g in group if g["quote"]), None)
        if quote:
            sentence, quoted = f"{sentence} {quote}", True
        line = f"{'שימו לב, ' if a['big'] else ''}{label}{a['special']}: {sentence} {temps_line(a['vals'], today, k == 0)}"
        for g in group:  # מה שמיוחד רק לאחד הימים
            extra = [] if g["calm"] else [p for p in g["parts"] if p not in shared]
            if extra:
                line += f" ב{g['label']}: {' '.join(extra)}"
        out.append(line)
    return out


def tonight_line(data, now):
    start = now.replace(hour=21, minute=0, second=0, microsecond=0)
    end = start + timedelta(hours=9)
    temps, clouds, rain = [], [], [0, 0, 0, 0]
    for r, loc in enumerate(data):
        h = loc["hourly"]
        for k, t in enumerate(h["time"]):
            if start <= datetime.fromisoformat(t) <= end:
                temps.append(h["temperature_2m"][k])
                clouds.append(h["cloud_cover"][k] or 0)
                rain[r] += h["precipitation"][k] or 0
    avg = rnd(sum(temps) / len(temps))
    cloud = sum(clouds) / len(clouds)
    sky = "בהיר" if cloud < 25 else "מעונן חלקית" if cloud < 60 else "מעונן"
    wet = [REGIONS[i][0] for i in range(4) if rain[i] >= 1]
    tail = f"עם גשם {_join(wet)}" if wet else "ויבש"
    return f"{pick(TONIGHT, now.date())}{leil(now.date())}: {feel(avg)}, {sky} {tail}. הטמפרטורה הממוצעת בארץ {num(avg)} מַעֲלוֹת."


def mm_words(n):
    """כמות גשם במילימטרים, בזכר."""
    if n == 1:
        return "מִילִימֶטֶר אֶחָד"
    if n == 2:
        return "שְׁנֵי מִילִימֶטְרִים"
    head = []
    if n >= 200:
        hundreds = ["מָאתַיִם", "שְׁלוֹשׁ מֵאוֹת", "אַרְבַּע מֵאוֹת", "חֲמֵשׁ מֵאוֹת", "שֵׁשׁ מֵאוֹת"]
        head, n = [hundreds[min(n // 100, 6) - 2]], n % 100
    if n:
        head.append(("וְ" if head else "") + num(n, male=True))
    return " ".join(head) + " מִילִימֶטְרִים"


def week_summary(data, now):
    days = [_day(data, now.date() - timedelta(days=k)) for k in range(6, -1, -1)]
    total = [sum(d[i]["mm"] for d in days) for i in range(4)]
    peak = max(v["max"] for d in days for v in d)
    wet = [REGIONS[i][0] for i in range(4) if total[i] >= 5]
    s = f"שבוע גשום, בעיקר {_join(wet)}." if wet else "שבוע יבש."
    amounts = [f"{REGIONS[i][0]} {mm_words(rnd(total[i]))}" for i in range(4) if rnd(total[i]) >= 1]
    if amounts:
        s += f" כמות הגשם שירדה השבוע, בערך: {', '.join(amounts)}."
    if peak >= 33 or (now.month in (12, 1, 2) and peak >= 25):
        s += f" היה חם מהרגיל, עד {num(rnd(peak))} מַעֲלוֹת."
    return "ולסיכום השבוע שחלף: " + s


def kinneret_line(k):
    if not k:
        return ""
    d, level = k
    diff = rnd((level - KINNERET_LOW_RED) * 100)
    day = DAY_NAMES[heb_day(d)]
    when = "יום שבת קודש" if day == "שבת" else f"יום {day}"
    m, cm = divmod(abs(diff), 100)
    size = []
    if m:
        size.append("מֶטֶר" if m == 1 else "שְׁנֵי מֶטְרִים" if m == 2 else f"{num(m, male=True)} מֶטְרִים")
    if cm:
        size.append("סַנְטִימֶטֶר אֶחָד" if cm == 1 else f"{num(cm, male=True)} סַנְטִימֶטְרִים")
    gap = " וְ".join(size)
    if diff < 0:
        state = f"נמוך {prefix('ב', gap)} מהקו האדום התחתון. יהי רצון לגשמי ברכה."
    elif diff == 0:
        state = "עומד בדיוק על הקו האדום התחתון."
    else:
        state = f"גבוה {prefix('ב', gap)} מהקו האדום התחתון."
    return f"ומה בַּכִּנֶּרֶת? נכון ל{when}, המפלס {state}"


def special_events(cfg, days):
    """אירועים שהוגדרו ב-config (ליקויים, שאלה ומטר וכו') שחלים בשבוע הקרוב."""
    iso = {d.isoformat() for d in days}
    return [e["text"] for e in cfg.get("events", []) if e.get("date") in iso]


def build(cfg, data, now, motzash, kinneret=None):
    """cfg = config['edition']. מחזיר את טקסט המהדורה (פסקאות)."""
    today = "מוצאי שבת קודש" if motzash else "יום " + DAY_NAMES[heb_day(now.date())]
    greet = "ערב טוב לכל חברי הקו הביטחוני של יראי השם" + (" וְשָׁבוּעַ טוֹב." if motzash else ".") + f" היום {today}."
    out = [f"{greet} אנחנו כאן עם תחזית מזג האוויר לשבוע הקרוב."]
    until = cfg.get("announcement_until")
    if cfg.get("announcement") and until and now.date().isoformat() <= until:
        out.append(cfg["announcement"])
    out.append(tonight_line(data, now))

    days = [now.date() + timedelta(days=k) for k in range(1, 8)]
    out += day_lines(data, days, now, tomorrow=True)

    events = special_events(cfg, days)
    if events:
        out.append(" ".join(events))
    if motzash:
        out.append(week_summary(data, now))
        k = kinneret_line(kinneret)
        if k:
            out.append(k)
    out.append(pick(CLOSE_MOTZASH if motzash else CLOSE_WEEKDAY, now.date()))
    return "\n\n".join(out)


PARASHA_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "parasha.json")
HEBDATES_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "hebdates.json")
IN_MONTH = {
    "Tishrei": "בְּתִשְׁרֵי", "Cheshvan": "בְּחֶשְׁוָן", "Kislev": "בְּכִסְלֵו", "Tevet": "בְּטֵבֵת", "Sh'vat": "בִּשְׁבָט",
    "Adar": "בַּאֲדָר", "Adar I": "בַּאֲדָר רִאשׁוֹן", "Adar II": "בַּאֲדָר שֵׁנִי", "Nisan": "בְּנִיסָן",
    "Iyyar": "בְּאִיָּר", "Sivan": "בְּסִיוָן", "Tamuz": "בְּתַמּוּז", "Av": "בְּאָב", "Elul": "בֶּאֱלוּל",
}


def _table(path, d):
    """הערך של התאריך בלוח מאומת, או None."""
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f).get(d.isoformat())
    except (OSError, ValueError) as e:
        warn("לוח לא נקרא:", path, e)
        return None


# התאריך העברי נאמר באותיות, "כף בית בטבת", ולא במספר (תיקון המשתמש 1/1/2027)
LETTERS = ["", "אָלֶף", "בֵּית", "גִּימֶל", "דָּלֶת", "הֵא", "וָו", "זַיִן", "חֵית", "טֵית"]
LETTER_TENS = ["", "יוּד", "כָּף", "לָמֶד"]
LETTERS_TTS = {"בֵּית": "בֵּט", "חֵית": "חֵט", "טֵית": "טֵט"}  # שיישמע bet ולא beyt


def letters(day):
    """יום בחודש בשמות האותיות: 22 -> כף בית, 15 -> טית וו."""
    if day in (15, 16):
        return f"{LETTERS[9]} {LETTERS[day - 9]}"
    return f"{LETTER_TENS[day // 10]} {LETTERS[day % 10]}".strip()


def heb_date(friday):
    """'כף בית בטבת' ליום שישי, או '' מחוץ ללוח (2027-2046, Hebcal מוצלב עם pyluach)."""
    found = _table(HEBDATES_FILE, friday)
    if not found:
        return ""
    return f"{letters(found[0])} {IN_MONTH[found[1]]}"


def parasha(shabbat):
    """(שם הפרשה, שבת מברכים?) לפי מנהג ארץ ישראל, או None: שבת של חג או תאריך שאינו בלוח.

    הלוח (2027-2046) נבנה מ-Hebcal והוצלב עם pyluach: כל 1,044 השבתות זהות בשני המקורות.
    """
    found = _table(PARASHA_FILE, shabbat)
    return tuple(found) if found else None


def erev_shabbat(today):
    """', כף בית בטבת, ערב שבת קודש, שבת מברכים, פרשת ...' ליום שישי; ריק בשאר הימים (בקשת המשתמש 1/1/2027)."""
    if heb_day(today) != 5:
        return ""
    found, day = parasha(today + timedelta(days=1)), heb_date(today)
    start = (f", {day}" if day else "") + ", ערב שבת קודש"
    if not found:
        return start
    name, mevarchim = found
    return f"{start},{' שבת מְבָרְכִים,' if mevarchim else ''} פָּרָשַׁת {name}"


def build_holy(cfg, data, now, holy, yomtov):
    """מהדורה קצרה לשישי ולערב חג: רק ימי השבת והחג עצמם. holy = רשימת הימים, yomtov = תאריכי החגים."""
    shabbat = any(heb_day(d) == 6 for d in holy)
    chag = any(d.isoformat() in yomtov for d in holy)
    what = "לשבת קודש ולחג" if shabbat and chag else "לחג" if chag else "לשבת קודש"
    out = [f"בוקר טוב לכל חברי הקו הביטחוני של יראי השם. היום יום {DAY_NAMES[heb_day(now.date())]}"
           f"{erev_shabbat(now.date())}. "
           f"אנחנו כאן עם תחזית מזג האוויר {what}."]
    night = "בליל שבת קודש" if heb_day(holy[0]) == 6 else "ליל החג"
    out.append(f"{night}: {tonight_line(data, now).split(': ', 1)[1]}")
    out += day_lines(data, holy, now, salt=lambda n: 4 + n % 2)  # משפטי רגיעה שמתאימים לשבת
    events = special_events(cfg, holy)
    if events:
        out.append(" ".join(events))
    close = "שבת שלום וְחַג שָׂמֵחַ" if shabbat and chag else "חג שמח" if chag else "שבת שלום"
    out.append(f"{close} ובשורות טובות.")
    return "\n\n".join(out)
