# -*- coding: utf-8 -*-
"""כלים משותפים: רשת עם ניסיונות חוזרים, מילים מנוקדות, מספרים וזמנים."""
from datetime import timedelta
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

UA = {"User-Agent": "weather-ivr/3.0"}


def log(*a):
    print(*a, flush=True)


def warn(*a):
    print("אזהרה:", *a, file=sys.stderr, flush=True)


def retry(fn, tries=4, delay=5, what="פעולה"):
    """מריץ fn עד tries פעמים, עם המתנה הולכת וגדלה. זורק את השגיאה האחרונה."""
    last = None
    for k in range(tries):
        try:
            return fn()
        except Exception as e:  # noqa: BLE001 - כל כישלון רשת/שרת מצדיק ניסיון נוסף
            last = e
            if k < tries - 1:
                warn(f"{what} נכשלה (ניסיון {k + 1}/{tries}): {e}. מנסה שוב בעוד {delay * (k + 1)} שניות")
                time.sleep(delay * (k + 1))
    raise last


def http_get_json(url, params, timeout=60, tries=4):
    full = url + "?" + urllib.parse.urlencode(params)

    def go():
        req = urllib.request.Request(full, headers=UA)
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = json.loads(r.read().decode("utf-8"))
        if isinstance(data, dict) and data.get("error"):
            raise RuntimeError(str(data.get("reason", data))[:300])
        return data

    return retry(go, tries=tries, what=url.split("/")[2])


def safe_list_get(lst, i):
    try:
        return lst[i]
    except (IndexError, TypeError, KeyError):
        return None


def http_post(url, body, headers=None, timeout=120):
    req = urllib.request.Request(url, data=body, headers={**UA, **(headers or {})})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8")


# ---------------------------------------------------------------- עברית
DAY_NAMES = ["רִאשׁוֹן", "שֵׁנִי", "שְׁלִישִׁי", "רְבִיעִי", "חֲמִישִׁי", "שִׁשִּׁי", "שַׁבָּת"]
DEG = "מַעֲלוֹת"
MM = "מִילִימֶטֶר"
KMH = "קִילוֹמֶטֶר לְשָׁעָה"
UNTIL = "עַד"
PERCENT = "אָחוּז"


def heb_day(d):
    """0=ראשון ... 6=שבת"""
    return (d.weekday() + 1) % 7


# {'YYYY-MM-DD': 'שם היום המיוחד'} - נטען מ-run.py / edition.py (ראו wx/special.py)
SPECIAL = {}


def special(d):
    """', פורים' אם יש ביום הזה משהו מיוחד, אחרת ''. לכותרות של יום בתחזית."""
    name = SPECIAL.get(d.isoformat())
    return f", {name}" if name else ""


# ימים שלא מתחילים בשקיעה (צומות שמתחילים בעלות השחר) או שאין להם "ליל" (ערבי חג)
_NO_NIGHT = ("צוֹם", "תַּעֲנִית", "עֶרֶב")


def night_special(d):
    """היום העברי מתחיל בשקיעה: שם המועד של הלילה שמתחיל בערב של התאריך d (כלומר של d+1), או ''."""
    names = SPECIAL.get((d + timedelta(days=1)).isoformat(), "")
    return ", ".join(n for n in names.split(", ")
                     if n and (n == "צוֹם תִּשְׁעָה בְּאָב" or not n.startswith(_NO_NIGHT))).replace("צוֹם תִּשְׁעָה", "תִּשְׁעָה")


def leil(d):
    """', לֵיל ראש חודש ...' לכותרות של ערב ולילה."""
    name = night_special(d)
    return f", לֵיל {name}" if name else ""


def day_name(d):
    """'יוֹם שְׁלִישִׁי' / 'יוֹם שַׁבַּת קוֹדֶשׁ'"""
    i = heb_day(d)
    return "יוֹם שַׁבַּת קוֹדֶשׁ" if i == 6 else f"יוֹם {DAY_NAMES[i]}"


def day_label(d):
    """'בְּיוֹם שְׁלִישִׁי' / 'בְּיוֹם שַׁבַּת קוֹדֶשׁ'"""
    i = heb_day(d)
    return "בְּיוֹם שַׁבַּת קוֹדֶשׁ" if i == 6 else f"בְּיוֹם {DAY_NAMES[i]}"


def num(x):
    n = int(round(x))
    return f"מִינוּס {abs(n)}" if n < 0 else str(n)


def trange(lo, hi):
    lo, hi = int(round(lo)), int(round(hi))
    if lo > hi:
        lo, hi = hi, lo
    if lo == hi:
        return f"{num(hi)} {DEG}"
    return f"{num(lo)} {UNTIL} {num(hi)} {DEG}"


def with_vav(word):
    """ו' החיבור בניקוד נכון: וּבַגָּלִיל / וְהַקָּנָדִי / וִירוּשָׁלַיִם"""
    if not word:
        return word
    if word[0] in "בומפ":
        k = 1
        while k < len(word) and "֑" <= word[k] <= "ׇ":
            k += 1
        marks = word[1:k].replace("ּ", "")
        return "וּ" + word[0] + marks + word[k:]
    if word[0] == "י" and len(word) > 1 and word[1] == "ְ":
        return "וִי" + word[2:]
    return "וְ" + word


def join_places(names):
    """'א, ב וּג'"""
    names = [n for n in names if n]
    if not names:
        return ""
    if len(names) == 1:
        return names[0]
    return ", ".join(names[:-1]) + " " + with_vav(names[-1])


def clock(dt):
    """'בְּשָׁעָה 17' / 'בְּשָׁעָה 17 וַחֲצִי' / 'בְּשָׁעָה 6 וְ40 דַּקּוֹת' - מעוגל כלפי מטה ל-5 דקות"""
    h, m = dt.hour, (dt.minute // 5) * 5
    if m == 0:
        tail = ""
    elif m == 15:
        tail = " וָרֶבַע"
    elif m == 30:
        tail = " וַחֲצִי"
    else:
        tail = f" וְ{m} דַּקּוֹת"
    return f"בְּשָׁעָה {h}{tail}"
