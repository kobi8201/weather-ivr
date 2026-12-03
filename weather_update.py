# -*- coding: utf-8 -*-
"""
עדכון מזג אוויר ארצי אוטומטי לקו ימות המשיח.

בכל הרצה:
 1. מושך תחזית מ-Open-Meteo לכל האזורים שב-config.json (תחזית + 6 מודלים + אנסמבלים).
 2. בודק אם עכשיו זמן עדכון (כולל מצב תגבור) ושלא שבת/חג.
 3. מחבר עדכון קצר (000.tts) והרחבת מודלים לחובבים (001.tts), עם ניקוד להקראה ברורה.
 4. מעלה את שני הקבצים לשלוחה בימות המשיח.

  python weather_update.py            # הרצה רגילה (מתוזמנת)
  python weather_update.py --dry-run  # הדפסה בלבד
  python weather_update.py --force    # העלאה עכשיו גם אם זה לא זמן עדכון
"""
import argparse
import json
import os
import re
import statistics
import sys
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
YEMOT_API = "https://www.call2all.co.il/ym/api/"
NIKUD_RE = re.compile("[֑-ׇ]")

DAY_NAMES = ["רִאשׁוֹן", "שֵׁנִי", "שְׁלִישִׁי", "רְבִיעִי", "חֲמִישִׁי", "שִׁשִּׁי", "שַׁבָּת"]

# ---------------------------------------------------------------- מילים מנוקדות
W = {
    "deg": "מַעֲלוֹת", "mm": "מִילִימֶטֶר", "kmh": "קִילוֹמֶטֶר לְשָׁעָה", "until": "עַד",
    "approx": "בְּעֵרֶךְ", "minus": "מִינוּס", "percent": "אָחוּז",
    "today": "הַיּוֹם", "tonight": "הַלַּיְלָה", "tomorrow": "מָחָר", "later": "בְּהֶמְשֵׁךְ",
}
SKY = {
    0: "בָּהִיר", 1: "בָּהִיר עַד מְעֻנָּן חֶלְקִית", 2: "מְעֻנָּן חֶלְקִית", 3: "מְעֻנָּן",
    45: "עֲרָפֶל", 48: "עֲרָפֶל",
}


# ---------------------------------------------------------------- כלים
def http_get_json(url, params, timeout=40):
    full = url + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(full, headers={"User-Agent": "weather-ivr/2.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def http_post_form(url, data, timeout=60):
    body = urllib.parse.urlencode(data).encode("utf-8")
    req = urllib.request.Request(url, data=body, headers={"User-Agent": "weather-ivr/2.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8")


def safe(lst, i, default=None):
    try:
        v = lst[i]
        return default if v is None else v
    except (IndexError, TypeError, KeyError):
        return default


def num(x):
    n = int(round(x))
    return f"{W['minus']} {abs(n)}" if n < 0 else str(n)


def trange(lo, hi):
    lo, hi = int(round(lo)), int(round(hi))
    if lo == hi:
        return f"{num(hi)} {W['deg']}"
    return f"{num(lo)} {W['until']} {num(hi)} {W['deg']}"


def heb_day(d):
    """0=ראשון ... 6=שבת"""
    return (d.weekday() + 1) % 7


def day_name(d, hour=12):
    i = heb_day(d)
    if i == 6 and hour >= 18:
        return "מוֹצָאֵי שַׁבָּת"
    return "שַׁבָּת" if i == 6 else f"יוֹם {DAY_NAMES[i]}"


def day_label(d):
    i = heb_day(d)
    return "בְּשַׁבָּת" if i == 6 else f"בְּיוֹם {DAY_NAMES[i]}"


def join_places(names):
    """'בגליל, בגוש דן וּבירושלים'"""
    names = list(names)
    if len(names) == 1:
        return names[0]
    return ", ".join(names[:-1]) + " " + with_vav(names[-1])


def with_vav(word):
    """ו' החיבור בניקוד נכון: וּבַגָּלִיל / וְהַקָּנָדִי"""
    if word and word[0] in "בומפ":
        k = 1
        while k < len(word) and "֑" <= word[k] <= "ׇ":
            k += 1
        marks = word[1:k].replace("ּ", "")  # בלי דגש אחרי וּ
        return "וּ" + word[0] + marks + word[k:]
    return "וְ" + word


def as_list(x):
    return x if isinstance(x, list) else [x]


# ---------------------------------------------------------------- משיכת נתונים
def coords(regions):
    return {
        "latitude": ",".join(str(r["latitude"]) for r in regions),
        "longitude": ",".join(str(r["longitude"]) for r in regions),
        "timezone": "Asia/Jerusalem",
    }


def fetch_forecast(regions):
    return as_list(http_get_json("https://api.open-meteo.com/v1/forecast", {
        **coords(regions), "forecast_days": 8,
        "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_sum,"
                 "precipitation_probability_max,wind_gusts_10m_max,uv_index_max,snowfall_sum,sunset",
        "hourly": "temperature_2m,precipitation,precipitation_probability,wind_gusts_10m,weather_code",
    }))


def fetch_models(regions, models):
    try:
        return as_list(http_get_json("https://api.open-meteo.com/v1/forecast", {
            **coords(regions), "forecast_days": 7, "models": ",".join(models),
            "daily": "temperature_2m_max,temperature_2m_min,precipitation_sum,wind_gusts_10m_max",
        }))
    except Exception as e:
        print("אזהרה: כשל במשיכת מודלים:", e, file=sys.stderr)
        return None


def fetch_ensemble(regions, model):
    try:
        data = as_list(http_get_json("https://ensemble-api.open-meteo.com/v1/ensemble", {
            **coords(regions), "forecast_days": 7, "daily": "precipitation_sum", "models": model,
        }))
    except Exception as e:
        print("אזהרה: כשל באנסמבל", model, e, file=sys.stderr)
        return None
    result = []
    for loc in data:
        daily = loc.get("daily", {})
        members = [v for k, v in daily.items() if k.startswith("precipitation_sum")]
        days = []
        for i in range(len(daily.get("time", []))):
            vals = [m[i] for m in members if m[i] is not None]
            days.append({
                "p_rain": 100 * sum(v >= 1 for v in vals) / len(vals),
                "p_heavy": 100 * sum(v >= 10 for v in vals) / len(vals),
            } if vals else None)
        result.append(days)
    return result


def fetch_yomtov_dates(years):
    dates = set()
    for y in years:
        data = http_get_json("https://www.hebcal.com/hebcal", {
            "v": 1, "cfg": "json", "maj": "on", "i": "on", "year": y,
            "c": "off", "s": "off", "mod": "off", "nx": "off", "ss": "off", "mf": "off",
        })
        for it in data.get("items", []):
            if it.get("yomtov"):
                dates.add(date.fromisoformat(it["date"][:10]))
    return dates


# ---------------------------------------------------------------- מבנה נתונים לאזור
class Region:
    def __init__(self, cfg, fc, models_data, ens, model_names):
        self.name = cfg["name"]
        self.d = fc["daily"]
        self.h = fc["hourly"]
        self.dates = [date.fromisoformat(t) for t in self.d["time"]]
        self.model_names = model_names
        self.md = models_data["daily"] if models_data else None
        self.ens = ens  # {"ecmwf_ifs025": [...], "gfs025": [...]}
        # כמות הגשם בעדכון הקצר = חציון המודלים, הסתברות = אנסמבל אירופי
        if self.md:
            for i, t in enumerate(self.d["time"]):
                if t in self.md["time"]:
                    vals = self.model_vals("precipitation_sum", self.md["time"].index(t))
                    if vals:
                        self.d["precipitation_sum"][i] = statistics.median(v for _, v in vals)
        e = ens.get("ecmwf_ifs025")
        if e:
            for i in range(min(len(e), len(self.dates))):
                if e[i]:
                    self.d["precipitation_probability_max"][i] = e[i]["p_rain"]

    def model_vals(self, var, j):
        if not self.md:
            return []
        out = []
        for key, heb in self.model_names.items():
            v = safe(self.md.get(f"{var}_{key}"), j)
            if v is not None:
                out.append((heb, v))
        return out

    def idx(self, d):
        return self.dates.index(d) if d in self.dates else None

    def day(self, i, var, default=0):
        return safe(self.d.get(var), i, default)


# ---------------------------------------------------------------- טקסטים
def sky_text(code):
    if code in SKY:
        return SKY[code]
    if 51 <= code <= 57:
        return "מְעֻנָּן עִם טִפְטוּף"
    if 71 <= code <= 77 or code in (85, 86):
        return "שֶׁלֶג"
    if code >= 95:
        return "סוּפוֹת רְעָמִים"
    return "מְעֻנָּן"


def rain_level(mm, prob, th):
    """0=אין, 1=אפשרות, 2=קל, 3=גשם, 4=חזק, 5=כבד מאוד"""
    mm, prob = mm or 0, prob or 0
    if mm >= th["very_heavy_rain_mm"]:
        return 5
    if mm >= th["heavy_rain_mm"]:
        return 4
    if mm >= 5:
        return 3
    if mm >= 1:
        return 2
    if mm >= 0.2 or prob >= 40:
        return 1
    return 0


def rain_text(mm, prob, th):
    lv = rain_level(mm, prob, th)
    amount = f", {W['approx']} {num(mm)} {W['mm']}"
    return {
        0: None,
        1: "אֶפְשָׁרוּת לְגֶשֶׁם מְקוֹמִי",
        2: "גֶּשֶׁם קַל",
        3: "גֶּשֶׁם" + amount,
        4: "גֶּשֶׁם חָזָק" + amount,
        5: "גֶּשֶׁם כָּבֵד מְאוֹד" + amount,
    }[lv]


def wind_text(gust, th):
    if gust >= th["strong_gusts_kmh"]:
        return f"רוּחוֹת חֲזָקוֹת, עִם מַשָּׁבִים {W['until']} {num(gust)} {W['kmh']}"
    if gust >= 45:
        return "רוּחַ עֵרָה"
    return None


def region_day_sentence(r, i, th):
    rain = rain_text(r.day(i, "precipitation_sum"), r.day(i, "precipitation_probability_max"), th)
    code = r.day(i, "weather_code")
    main = rain if rain else sky_text(code)
    if rain and code >= 95:
        main += ", וְסוּפוֹת רְעָמִים"
    parts = [f"{r.name}: {main}, {trange(r.day(i, 'temperature_2m_min'), r.day(i, 'temperature_2m_max'))}"]
    w = wind_text(r.day(i, "wind_gusts_10m_max"), th)
    if w:
        parts.append(w)
    return ", ".join(parts) + "."


def coverage_text(levels_by_region, skies_by_region, th):
    """תיאור ארצי במשפט אחד."""
    n = len(levels_by_region)
    rainy = [name for name, lv in levels_by_region.items() if lv >= 2]
    heavy = [name for name, lv in levels_by_region.items() if lv >= 4]
    maybe = [name for name, lv in levels_by_region.items() if lv == 1]
    if rainy:
        s = "גֶּשֶׁם בְּרֹב חֶלְקֵי הָאָרֶץ" if len(rainy) >= n - 1 else "גֶּשֶׁם " + join_places(rainy)
        if heavy:
            s += ", חָזָק בִּמְיֻחָד " + join_places(heavy)
        return s
    skies = list(skies_by_region.values())
    s = max(set(skies), key=skies.count) + " בְּרֹב הָאָרֶץ"
    if maybe:
        s += ". אֶפְשָׁרוּת לְגֶשֶׁם מְקוֹמִי " + join_places(maybe)
    return s


def night_stats(r, start):
    h = r.h
    end = (start + timedelta(days=1)).replace(hour=7) if start.hour >= 7 else start.replace(hour=7)
    idx = [i for i, t in enumerate(h["time"]) if start <= datetime.fromisoformat(t) < end]
    if not idx:
        return None
    codes = [h["weather_code"][i] or 0 for i in idx]
    return {
        "tmin": min(h["temperature_2m"][i] for i in idx),
        "rain": sum(h["precipitation"][i] or 0 for i in idx),
        "prob": max(h["precipitation_probability"][i] or 0 for i in idx),
        "gust": max(h["wind_gusts_10m"][i] or 0 for i in idx),
        "code": max(set(codes), key=codes.count),
        "storm": any(c >= 95 for c in codes),
    }


def night_text(regions, start, th):
    stats = {r.name: night_stats(r, start) for r in regions}
    stats = {k: v for k, v in stats.items() if v}
    if not stats:
        return None
    levels = {k: rain_level(v["rain"], v["prob"], th) for k, v in stats.items()}
    skies = {k: sky_text(v["code"]) for k, v in stats.items()}
    parts = [coverage_text(levels, skies, th)]
    storms = [k for k, v in stats.items() if v["storm"]]
    if storms:
        parts.append("יִתָּכְנוּ סוּפוֹת רְעָמִים " + join_places(storms))
    windy = [k for k, v in stats.items() if v["gust"] >= th["strong_gusts_kmh"]]
    if windy:
        parts.append("רוּחוֹת חֲזָקוֹת " + join_places(windy))
    cold = min(stats.items(), key=lambda kv: kv[1]["tmin"])
    parts.append(f"הַטֶּמְפֶּרָטוּרָה הַנְּמוּכָה בְּיוֹתֵר {cold[0]}, {W['until']} {num(cold[1]['tmin'])} {W['deg']}")
    return ". ".join(parts) + "."


def day_overview(regions, d, th):
    levels, skies, highs = {}, {}, []
    for r in regions:
        i = r.idx(d)
        if i is None:
            continue
        levels[r.name] = rain_level(r.day(i, "precipitation_sum"), r.day(i, "precipitation_probability_max"), th)
        skies[r.name] = sky_text(r.day(i, "weather_code"))
        highs.append((r.name, r.day(i, "temperature_2m_max")))
    if not levels:
        return None
    lo = min(highs, key=lambda x: x[1])
    hi = max(highs, key=lambda x: x[1])
    return (coverage_text(levels, skies, th)
            + f". טֶמְפֶּרָטוּרוֹת מְרַבִּיּוֹת: {num(lo[1])} {W['deg']} {lo[0]}, {W['until']} {num(hi[1])} {hi[0]}.")


def detect_extremes(regions, today, th):
    """התראות מאוחדות ל-48 השעות הקרובות: [(טקסט)]"""
    groups = {}  # (יום, סוג) -> [(region, value)]
    for off, lbl in ((0, W["today"]), (1, W["tomorrow"])):
        d = today + timedelta(days=off)
        for r in regions:
            i = r.idx(d)
            if i is None:
                continue
            rain = r.day(i, "precipitation_sum")
            mv = r.model_vals("precipitation_sum", r.md["time"].index(d.isoformat())) if r.md and d.isoformat() in r.md["time"] else []
            if mv:
                rain = max(rain, statistics.median(v for _, v in mv))
            checks = [
                ("snow", r.day(i, "snowfall_sum") > 0.2, 0),
                ("vheavy", rain >= th["very_heavy_rain_mm"], rain),
                ("heavy", th["heavy_rain_mm"] <= rain < th["very_heavy_rain_mm"], rain),
                ("storm", r.day(i, "weather_code") >= 95, 0),
                ("wind", r.day(i, "wind_gusts_10m_max") >= th["strong_gusts_kmh"], r.day(i, "wind_gusts_10m_max")),
                ("xheat", r.day(i, "temperature_2m_max", 20) >= th["extreme_heat_c"], r.day(i, "temperature_2m_max", 20)),
                ("heat", th["heat_c"] <= r.day(i, "temperature_2m_max", 20) < th["extreme_heat_c"], r.day(i, "temperature_2m_max", 20)),
                ("cold", r.day(i, "temperature_2m_min", 10) <= th["cold_min_c"], r.day(i, "temperature_2m_min", 10)),
            ]
            for kind, hit, val in checks:
                if hit:
                    groups.setdefault((lbl, kind), []).append((r.name, val))
    alerts = []
    for (lbl, kind), items in groups.items():
        places = join_places(n for n, _ in items)
        vals = [v for _, v in items]
        alerts.append({
            "snow": f"{lbl} יִתָּכֵן שֶׁלֶג {places}",
            "vheavy": f"{lbl} צָפוּי גֶּשֶׁם כָּבֵד מְאוֹד {places}, עִם חֲשָׁשׁ לְהֲצָפוֹת",
            "heavy": f"{lbl} צָפוּי גֶּשֶׁם חָזָק {places}",
            "storm": f"{lbl} צְפוּיוֹת סוּפוֹת רְעָמִים {places}",
            "wind": f"{lbl} צְפוּיוֹת רוּחוֹת חֲזָקוֹת {places}, עִם מַשָּׁבִים {W['until']} {num(max(vals))} {W['kmh']}",
            "xheat": f"{lbl} צָפוּי עֹמֶס חוֹם כָּבֵד {places}, {W['until']} {num(max(vals))} {W['deg']}",
            "heat": f"{lbl} צָפוּי חַם מְאוֹד {places}, {W['until']} {num(max(vals))} {W['deg']}",
            "cold": f"{lbl} צָפוּי קַר מְאוֹד {places}, {W['until']} {num(min(vals))} {W['deg']}",
        }[kind])
    return alerts


def uv_note(regions, d, th):
    for r in regions:
        i = r.idx(d)
        if i is not None and r.day(i, "uv_index_max") >= th["uv_very_high"] and r.day(i, "precipitation_sum") < 1:
            return "קְרִינָה גְּבוֹהָה מְאוֹד. מֻמְלָץ לְהִמָּנַע מִשְּׁהִיָּה בַּשֶּׁמֶשׁ בִּשְׁעוֹת הַצָּהֳרַיִם, וְלִשְׁתּוֹת הַרְבֵּה."
    return None


def build_summary(regions, now, slot, alerts, th):
    today = now.date()
    L = [f"שָׁלוֹם. זֶהוּ עִדְכּוּן מֶזֶג הָאֲוִיר לְכָל הָאָרֶץ, {day_name(today, slot.hour)}, בְּשָׁעָה {slot.hour}."]
    if alerts:
        L.append("שִׂימוּ לֵב. " + ". ".join(alerts) + ".")

    def regional(d, title):
        L.append(title + ": " + (day_overview(regions, d, th) or ""))
        for r in regions:
            i = r.idx(d)
            if i is not None:
                L.append(region_day_sentence(r, i, th))
        u = uv_note(regions, d, th)
        if u:
            L.append(u)

    tomorrow = today + timedelta(days=1)
    if slot.hour < 12:
        regional(today, W["today"])
        n = night_text(regions, now.replace(hour=19, minute=0, second=0, microsecond=0), th)
        if n:
            L.append(f"{W['tonight']}: {n}")
        o = day_overview(regions, tomorrow, th)
        if o:
            L.append(f"{W['tomorrow']}, {day_name(tomorrow)}: {o}")
        later = [today + timedelta(days=2)]
    else:
        n = night_text(regions, now.replace(minute=0, second=0, microsecond=0), th)
        if n:
            L.append(f"{W['tonight']}: {n}")
        regional(tomorrow, f"{W['tomorrow']}, {day_name(tomorrow)}")
        later = [today + timedelta(days=2), today + timedelta(days=3)]

    trend = []
    for d in later:
        levels, skies = {}, {}
        for r in regions:
            i = r.idx(d)
            if i is not None:
                levels[r.name] = rain_level(r.day(i, "precipitation_sum"), r.day(i, "precipitation_probability_max"), th)
                skies[r.name] = sky_text(r.day(i, "weather_code"))
        if levels:
            trend.append(f"{day_label(d)}: {coverage_text(levels, skies, th)}")
    if trend:
        L.append(f"{W['later']}. " + ". ".join(trend) + ".")
    L.append("לְפֵרוּט תַּחֲזִית הַמּוֹדֶלִים, לְחוֹבְבֵי מֶזֶג הָאֲוִיר, הַמְשִׁיכוּ לְהַאֲזִין.")
    return "\n".join(L)


def agreement(vals):
    spread = max(vals) - min(vals)
    ref = max(statistics.mean(vals), 3)
    if spread <= 3 or spread / ref < 0.5:
        return "גְּבוֹהָה"
    if spread / ref < 1.2:
        return "בֵּינוֹנִית"
    return "נְמוּכָה"


def build_models(regions, now, slot, model_names, th):
    if not regions[0].md:
        return "פֵּרוּט הַמּוֹדֶלִים אֵינוֹ זָמִין כָּרֶגַע. תּוֹדָה שֶׁהֶאֱזַנְתֶּם."
    today = now.date()
    L = [f"הַרְחָבָה לְחוֹבְבֵי מֶזֶג הָאֲוִיר. נִבְחֲנוּ {len(model_names)} מוֹדֶלִים: "
         + join_places(model_names.values()) + "."]
    focus = [today, today + timedelta(days=1)] if slot.hour < 12 else [today + timedelta(days=1), today + timedelta(days=2)]

    for k, d in enumerate(focus):
        j = regions[0].md["time"].index(d.isoformat()) if d.isoformat() in regions[0].md["time"] else None
        if j is None:
            continue
        title = W["today"] if d == today else (f"{W['tomorrow']}, {day_name(d)}" if d == today + timedelta(days=1) else day_name(d))
        lines = []
        for r in regions:
            vals = r.model_vals("precipitation_sum", j)
            if not vals or max(v for _, v in vals) < 1:
                continue
            nums = [v for _, v in vals]
            if k == 0:
                detail = ", ".join(f"{n} {num(v)}" for n, v in vals)
                lines.append(f"{r.name}: {detail}. הַהַסְכָּמָה {agreement(nums)}.")
            else:
                lines.append(f"{r.name}: {num(min(nums))} {W['until']} {num(max(nums))} {W['mm']}, הַסְכָּמָה {agreement(nums)}.")
        hot = []
        for r in regions:
            tmax = [v for _, v in r.model_vals("temperature_2m_max", j)]
            if tmax and max(tmax) >= th["heat_c"] - 2:
                hot.append(f"{r.name} {trange(min(tmax), max(tmax))}")
        if lines:
            L.append(f"{title}. כַּמֻּיּוֹת גֶּשֶׁם לְפִי הַמּוֹדֶלִים, בְּ{W['mm']}:")
            L.extend(lines)
        else:
            L.append(f"{title}: כָּל הַמּוֹדֶלִים צוֹפִים יוֹם לְלֹא גֶּשֶׁם מַשְׁמָעוּתִי בְּכָל הָאָרֶץ.")
        if hot:
            L.append("טֶמְפֶּרָטוּרָה מְרַבִּית לְפִי הַמּוֹדֶלִים: " + ". ".join(hot) + ".")
        for ens_key, ens_name in (("ecmwf_ifs025", "הָאֵירוֹפִּי"), ("gfs025", "הָאֲמֵרִיקָאִי")):
            groups = {}
            for r in regions:
                e = r.ens.get(ens_key)
                ei = (d - today).days
                if e and ei < len(e) and e[ei] and e[ei]["p_rain"] >= 10:
                    groups.setdefault(int(5 * round(e[ei]["p_rain"] / 5)), []).append(r.name)
            if groups:
                ps = [f"{p} {W['percent']} {join_places(n)}" for p, n in sorted(groups.items(), reverse=True)]
                L.append(f"בָּאַנְסַמְבֶּל {ens_name}, הַסִּכּוּי לְגֶשֶׁם: " + ". ".join(ps) + ".")

    # מבט לשבוע
    signals = []
    md_dates = regions[0].md["time"]
    for j in range(len(md_dates)):
        d = date.fromisoformat(md_dates[j])
        if d <= focus[-1]:
            continue
        rain_r, heat_r, wind_r = [], [], []
        for r in regions:
            rains = [v for _, v in r.model_vals("precipitation_sum", j)]
            tmax = [v for _, v in r.model_vals("temperature_2m_max", j)]
            gusts = [v for _, v in r.model_vals("wind_gusts_10m_max", j)]
            if rains and sum(v >= 5 for v in rains) >= max(2, (len(rains) + 1) // 2):
                rain_r.append(r.name)
            if tmax and sum(v >= th["heat_c"] for v in tmax) >= max(2, (len(tmax) + 1) // 2):
                heat_r.append(r.name)
            if gusts and sum(v >= th["strong_gusts_kmh"] for v in gusts) >= max(2, (len(gusts) + 1) // 2):
                wind_r.append(r.name)
        parts = []
        if rain_r:
            parts.append("גֶּשֶׁם מַשְׁמָעוּתִי " + join_places(rain_r))
        if heat_r:
            parts.append("חוֹם כָּבֵד " + join_places(heat_r))
        if wind_r:
            parts.append("רוּחוֹת חֲזָקוֹת " + join_places(wind_r))
        if parts:
            signals.append(f"{day_label(d)}: " + ". ".join(parts))
    if signals:
        L.append("מַבָּט לַיָּמִים הַבָּאִים, לְפִי רֹב הַמּוֹדֶלִים. " + ". ".join(signals) + ".")
    else:
        L.append("מַבָּט לַיָּמִים הַבָּאִים: אֵין כָּרֶגַע סִימָנִים לְאֵירוּעַ קִיצוֹנִי.")

    totals = []
    start = md_dates.index(today.isoformat()) if today.isoformat() in md_dates else 0
    for r in regions:
        per_model = {}
        for j in range(start, len(md_dates)):
            for n, v in r.model_vals("precipitation_sum", j):
                per_model[n] = per_model.get(n, 0) + v
        if per_model:
            med = statistics.median(per_model.values())
            if med >= 2:
                totals.append(f"{r.name} {num(med)}")
    if totals:
        L.append(f"כַּמּוּת הַגֶּשֶׁם הַמִּצְטַבֶּרֶת לַשָּׁבוּעַ הַקָּרוֹב, בְּ{W['mm']}: " + ", ".join(totals) + ".")
    L.append("הַנְּתוּנִים מִשֵּׁרוּת אוֹפֶּן מֶטֶאוֹ. תּוֹדָה שֶׁהֶאֱזַנְתֶּם.")
    return "\n".join(L)


# ---------------------------------------------------------------- שבת וזמנים
def local_now(fc):
    off = fc.get("utc_offset_seconds", 7200)
    return datetime.now(timezone.utc).astimezone(timezone(timedelta(seconds=off))).replace(tzinfo=None)


def target_slot(now):
    t = now.replace(minute=0, second=0, microsecond=0)
    if now.minute >= 40:
        t += timedelta(hours=1)
    return t


def is_blocked_holy_time(now, forecasts, guard, yomtov):
    today = now.date()
    sunsets = []
    for fc in forecasts:
        d = fc["daily"]
        if today.isoformat() in d["time"]:
            sunsets.append(datetime.fromisoformat(d["sunset"][d["time"].index(today.isoformat())]))
    if not sunsets:
        sunsets = [now.replace(hour=16, minute=30)]
    before = min(sunsets) - timedelta(minutes=guard["minutes_before_sunset"])
    after = max(sunsets) + timedelta(minutes=guard["minutes_after_sunset"])
    holy_today = heb_day(today) == 6 or today in yomtov
    holy_tomorrow = heb_day(today) == 5 or (today + timedelta(days=1)) in yomtov
    return (holy_today and now < after) or (holy_tomorrow and now >= before)


# ---------------------------------------------------------------- קול
def make_audio(text, out_path, voice, rate):
    """הופך טקסט לקובץ MP3 בקול ברור (Microsoft Edge TTS)."""
    import asyncio
    import edge_tts

    async def run():
        await edge_tts.Communicate(text, voice, rate=rate).save(out_path)

    asyncio.run(run())
    if os.path.getsize(out_path) < 1000:
        raise RuntimeError("קובץ הקול שנוצר ריק")
    return out_path


# ---------------------------------------------------------------- העלאה
def yemot_json(resp):
    try:
        j = json.loads(resp)
    except ValueError:
        raise RuntimeError("תשובה לא צפויה מימות: " + resp[:300])
    if j.get("responseStatus") != "OK":
        raise RuntimeError("פעולה בימות נכשלה: " + resp[:300])
    return j


def yemot_upload_audio(token, path, file_path):
    """העלאת קובץ שמע; ימות ממירה אותו לפורמט שלה (convertAudio=1)."""
    boundary = "----weather" + os.urandom(8).hex()
    with open(file_path, "rb") as f:
        data = f.read()
    crlf = "\r\n"
    body = b""
    for k, val in (("token", token), ("path", path), ("convertAudio", "1")):
        body += f'--{boundary}{crlf}Content-Disposition: form-data; name="{k}"{crlf}{crlf}{val}{crlf}'.encode()
    body += (f'--{boundary}{crlf}Content-Disposition: form-data; name="file"; filename="update.mp3"{crlf}'
             f"Content-Type: audio/mpeg{crlf}{crlf}").encode() + data + crlf.encode()
    body += f"--{boundary}--{crlf}".encode()
    req = urllib.request.Request(YEMOT_API + "UploadFile", data=body, headers={
        "Content-Type": f"multipart/form-data; boundary={boundary}", "User-Agent": "weather-ivr/2.0"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return yemot_json(r.read().decode("utf-8"))


def yemot_delete(token, path):
    try:
        yemot_json(http_post_form(YEMOT_API + "FileAction", {"token": token, "action": "delete", "what": path}))
        print("נמחק קובץ ישן:", path)
    except Exception:
        pass  # הקובץ כבר לא קיים


def yemot_upload(token, path, text):
    return yemot_json(http_post_form(YEMOT_API + "UploadTextFile", {"token": token, "what": path, "contents": text}))


# ---------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--config", default=os.path.join(HERE, "config.json"))
    ap.add_argument("--audio", action="store_true", help="ב-dry-run: גם ליצור קובץ קול מקומי לדוגמה")
    args = ap.parse_args()

    with open(args.config, encoding="utf-8") as f:
        cfg = json.load(f)
    th, model_names, reg_cfg = cfg["thresholds"], cfg["models"], cfg["regions"]

    forecasts = fetch_forecast(reg_cfg)
    now = local_now(forecasts[0])
    slot = target_slot(now)

    # בדיקת זמן לפני משיכת כל המודלים (חוסך זמן ריצה)
    key = str(heb_day(slot.date()))
    hhmm = slot.strftime("%H:%M")
    regular = hhmm in cfg["schedule"].get(key, [])
    mode = cfg["boost"]["mode"]
    maybe_extra = mode in ("on", "auto") and hhmm in cfg["boost"]["extra_times"].get(key, [])
    if not (regular or maybe_extra or args.force or args.dry_run):
        print(f"{now:%Y-%m-%d %H:%M} - לא זמן עדכון ({hhmm}). יוצא.")
        return

    models_data = fetch_models(reg_cfg, list(model_names)) or [None] * len(reg_cfg)
    ens_e = fetch_ensemble(reg_cfg, "ecmwf_ifs025") or [None] * len(reg_cfg)
    ens_g = fetch_ensemble(reg_cfg, "gfs025") or [None] * len(reg_cfg)
    regions = [Region(rc, forecasts[k], models_data[k], {"ecmwf_ifs025": ens_e[k], "gfs025": ens_g[k]}, model_names)
               for k, rc in enumerate(reg_cfg)]
    alerts = detect_extremes(regions, now.date(), th)

    extra = maybe_extra and (mode == "on" or bool(alerts))
    print(f"שעה {now:%Y-%m-%d %H:%M}, משבצת {hhmm}, רגיל={regular}, תגבור={extra}, התראות={len(alerts)}")
    if not (regular or extra or args.force or args.dry_run):
        print("תגבור לא פעיל כרגע (אין מזג אוויר קיצוני). יוצא.")
        return

    try:
        yomtov = fetch_yomtov_dates({now.year, (now + timedelta(days=2)).year})
    except Exception as e:
        print("אזהרה: לא הצלחתי לבדוק חגים:", e, file=sys.stderr)
        yomtov = set()
    if is_blocked_holy_time(now, forecasts, cfg["shabbat_guard"], yomtov):
        print("שבת או חג - לא מעלים.")
        if not args.dry_run:
            return

    summary = build_summary(regions, now, slot, alerts, th)
    models_txt = build_models(regions, now, slot, model_names, th)
    if not cfg.get("nikud", True):
        summary, models_txt = NIKUD_RE.sub("", summary), NIKUD_RE.sub("", models_txt)

    os.makedirs(os.path.join(HERE, "output"), exist_ok=True)
    with open(os.path.join(HERE, "output", "last_update.txt"), "w", encoding="utf-8") as f:
        f.write(summary + "\n\n----\n\n" + models_txt + "\n")
    print("\n===== עדכון קצר =====\n" + summary)
    print("\n===== הרחבת מודלים =====\n" + models_txt)

    # הכל בקובץ אחד: העדכון הקצר ואחריו ההרחבה
    full_text = summary + "\n\n" + models_txt
    v = cfg.get("voice", {})
    mp3 = os.path.join(HERE, "output", "last_update.mp3")

    if args.dry_run:
        if args.audio:
            make_audio(full_text, mp3, v.get("name", "he-IL-AvriNeural"), v.get("rate", "+0%"))
            print("\nקובץ קול לדוגמה:", mp3)
        print("\n(dry-run: לא הועלה)")
        return

    number, password = os.environ.get("YEMOT_NUMBER"), os.environ.get("YEMOT_PASSWORD")
    if not number or not password:
        sys.exit("חסרים YEMOT_NUMBER / YEMOT_PASSWORD")
    token = f"{number}:{password}"
    y = cfg["yemot"]
    base = y["extension_path"].rstrip("/")
    try:
        make_audio(full_text, mp3, v.get("name", "he-IL-AvriNeural"), v.get("rate", "+0%"))
        yemot_upload_audio(token, f"{base}/{y['audio_file']}", mp3)
        print("הועלה קובץ קול:", f"{base}/{y['audio_file']}")
    except Exception as e:
        # גיבוי: אם יצירת הקול נכשלה - מעלים טקסט שימות תקריא, כדי שתמיד יהיה עדכון
        print("אזהרה: הקול נכשל, מעלה טקסט במקום:", e, file=sys.stderr)
        yemot_upload(token, f"{base}/{y['fallback_text_file']}", full_text.replace("\n", " "))
        print("הועלה טקסט:", f"{base}/{y['fallback_text_file']}")
        return
    for old in y.get("remove_files", []):
        yemot_delete(token, f"{base}/{old}")
    print("הועלה בהצלחה:", base)


if __name__ == "__main__":
    main()
