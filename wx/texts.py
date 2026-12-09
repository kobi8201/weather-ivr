# -*- coding: utf-8 -*-
"""בניית הטקסטים המנוקדים לכל פינה בקו."""
import statistics
from datetime import timedelta

from .data import at
from .util import (DEG, KMH, MM, PERCENT, UNTIL, clock, day_label, day_name, heb_day, join_places, num,
                   trange, with_vav)

SKY = {0: "בָּהִיר", 1: "בָּהִיר", 2: "מְעֻנָּן חֶלְקִית", 3: "מְעֻנָּן", 45: "עֲרָפֶל", 48: "עֲרָפֶל"}


# ---------------------------------------------------------------- מילים
def sky_text(code):
    code = int(code or 0)
    if code in SKY:
        return SKY[code]
    if 51 <= code <= 57:
        return "מְעֻנָּן עִם טִפְטוּף"
    if 71 <= code <= 77 or code in (85, 86):
        return "שֶׁלֶג"
    if code >= 95:
        return "סוּפוֹת רְעָמִים"
    return "מְעֻנָּן"


def bet(name):
    """מוסיף ב' השימוש: בִּירוּשָׁלַיִם, בִּבְנֵי בְּרַק, בְּאַשְׁדּוֹד, בַּעֲרָד"""
    if len(name) < 2:
        return "בְּ" + name
    first, mark = name[0], name[1]
    if first in "בכפ":  # אחרי אות השימוש הדגש הקל נופל: בִּבְנֵי בְּרַק
        name = first + name[1:3].replace("ּ", "") + name[3:]
        mark = name[1]
    if mark == "ְ":  # שווא
        if first == "י":
            return "בִּי" + name[2:]
        return "בִּ" + name
    if mark == "ֲ":
        return "בַּ" + name
    if mark == "ֱ":
        return "בֶּ" + name
    if mark == "ֳ":
        return "בָּ" + name
    return "בְּ" + name


def day_from(d, today):
    if d == today:
        return "הַיּוֹם"
    if d == today + timedelta(days=1):
        return "מָחָר"
    return day_label(d)


def update_header(now):
    if heb_day(now.date()) == 6 and now.hour >= 17:
        when = "מִמּוֹצָאֵי שַׁבָּת"
    else:
        when = "מִ" + day_name(now.date()).replace("יוֹם", "יּוֹם", 1)
    return f"עִדְכּוּן {when}, {clock(now)}"


# ---------------------------------------------------------------- רמות גשם
def rain_cat_window(w):
    """0=יבש 1=אפשרות 2=קל 3=גשם 4=חזק"""
    mm, p = w["rain"], w["prob"]
    if mm >= 8 and p >= 50:
        return 4
    if mm >= 1 and p >= 50:
        return 3
    if (mm >= 0.3 and p >= 35) or p >= 60:
        return 2
    if mm >= 0.2 or p >= 30:
        return 1
    return 0


def rain_cat_day(mm, prob, th):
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


WINDOW_RAIN = {1: "אֶפְשָׁרוּת לְטִפְטוּף", 2: "מִדֵּי פַּעַם גֶּשֶׁם קַל", 3: "גֶּשֶׁם", 4: "גֶּשֶׁם חָזָק"}
DAY_RAIN = {1: "אֶפְשָׁרוּת לְגֶשֶׁם מְקוֹמִי", 2: "גֶּשֶׁם קַל", 3: "גֶּשֶׁם", 4: "גֶּשֶׁם חָזָק",
            5: "גֶּשֶׁם כָּבֵד מְאוֹד"}


def wind_text(gust, th):
    if gust >= th["strong_gusts_kmh"]:
        return f"רוּחוֹת חֲזָקוֹת, עִם מַשָּׁבִים {UNTIL} {num(gust)} {KMH}"
    if gust >= 45:
        return "רוּחַ עֵרָה"
    return None


def window_phrase(w, th):
    cat = rain_cat_window(w)
    if w["snow"] and cat >= 2:
        main = "יִתָּכֵן שֶׁלֶג"
    elif cat:
        main = WINDOW_RAIN[cat]
    else:
        main = sky_text(w["code"])
    if w["storm"] and w["prob"] >= 40 and "רְעָמִים" not in main:
        main += " וְסוּפוֹת רְעָמִים"
    if w["tmax"] - w["tmin"] <= 2:
        temp = f"בְּעֵרֶךְ {num((w['tmin'] + w['tmax']) / 2)} {DEG}"
    else:
        temp = trange(w["tmin"], w["tmax"])
    parts = [main, temp]
    if w["feel_min"] <= w["tmin"] - 3:
        parts.append(f"מַרְגִּישׁ כְּמוֹ {num(w['feel_min'])}")
    wt = wind_text(w["gust"], th)
    if wt:
        parts.append(wt)
    return ", ".join(parts)


def day_phrase(p, d, th, mm=None, prob=None):
    mm = p.day(d, "precipitation_sum") if mm is None else mm
    prob = p.day(d, "precipitation_probability_max") if prob is None else prob
    cat = rain_cat_day(mm, prob, th)
    code = int(p.day(d, "weather_code"))
    if cat and (71 <= code <= 77 or code in (85, 86)):
        main = "יִתָּכֵן שֶׁלֶג"
    else:
        main = DAY_RAIN[cat] if cat else sky_text(code)
    if cat and code >= 95:
        main += " וְסוּפוֹת רְעָמִים"
    parts = [main, trange(p.day(d, "temperature_2m_min"), p.day(d, "temperature_2m_max"))]
    wt = wind_text(p.day(d, "wind_gusts_10m_max"), th)
    if wt:
        parts.append(wt)
    return ", ".join(parts)


# ---------------------------------------------------------------- עיר
def city_windows(p, now):
    """רשימת חלונות זמן רלוונטיים: (כותרת קבוצה, תווית קצרה, תווית מלאה, התחלה, סוף)."""
    today = now.date()
    tmr = today + timedelta(days=1)
    wd = heb_day(today)
    out = []

    def add(group, short, full, s, e):
        s = max(s, now)
        if e - s >= timedelta(hours=1):
            out.append((group, short, full, s, e))

    if wd == 5 and now.hour < 14:  # שישי בבוקר - עד צאת השבת
        ss = p.sunset(today)
        sat = tmr
        ss2 = p.sunset(sat)
        add("הַיּוֹם", "בַּבֹּקֶר", "הַבֹּקֶר", at(today, 7), at(today, 11))
        add("הַיּוֹם", "בַּצָּהֳרַיִם וְלִקְרַאת שַׁבָּת", "לִקְרַאת שַׁבָּת", at(today, 11), ss)
        add("שַׁבָּת", "בְּלֵיל שַׁבָּת", "בְּלֵיל שַׁבָּת", ss, at(today, 23, 59))
        add("שַׁבָּת", "בַּבֹּקֶר", "בְּשַׁבָּת בַּבֹּקֶר", at(sat, 7), at(sat, 12))
        add("שַׁבָּת", "אַחַר הַצָּהֳרַיִם", "בְּשַׁבָּת אַחַר הַצָּהֳרַיִם", at(sat, 12), ss2)
        add("שַׁבָּת", "בְּמוֹצָאֵי שַׁבָּת", "בְּמוֹצָאֵי שַׁבָּת", ss2, ss2 + timedelta(hours=3))
        return out, [today + timedelta(days=2)]

    if now.hour < 12:
        add("הַיּוֹם", "בַּבֹּקֶר", "הַבֹּקֶר", at(today, 7), at(today, 10))
        add("הַיּוֹם", "בַּצָּהֳרַיִם", "בַּצָּהֳרַיִם", at(today, 12), at(today, 15))
        add("הַיּוֹם", "בָּעֶרֶב", "הָעֶרֶב", at(today, 17), at(today, 21))
        add("הַיּוֹם", "בַּלַּיְלָה", "הַלַּיְלָה", at(today, 21), at(tmr, 6))
        return out, [tmr, today + timedelta(days=2)]

    add("הָעֶרֶב וְהַלַּיְלָה", "הָעֶרֶב", "הָעֶרֶב", at(today, 17), at(today, 21))
    add("הָעֶרֶב וְהַלַּיְלָה", "הַלַּיְלָה", "הַלַּיְלָה", at(today, 21), at(tmr, 6))
    add("מָחָר", "בַּבֹּקֶר", "מָחָר בַּבֹּקֶר", at(tmr, 7), at(tmr, 10))
    add("מָחָר", "בַּצָּהֳרַיִם", "מָחָר בַּצָּהֳרַיִם", at(tmr, 12), at(tmr, 15))
    add("מָחָר", "בָּעֶרֶב", "מָחָר בָּעֶרֶב", at(tmr, 17), at(tmr, 21))
    return out, [today + timedelta(days=2), today + timedelta(days=3)]


def bottom_line(wins, th):
    rainy = [(full, rain_cat_window(w)) for (_, _, full, _, _), w in wins if rain_cat_window(w) >= 2]
    maybe = [full for (_, _, full, _, _), w in wins if rain_cat_window(w) == 1]
    s = []
    if rainy:
        strong = [f for f, c in rainy if c >= 4]
        if strong:
            s.append(f"צָפוּי גֶּשֶׁם חָזָק {join_places(strong)}. כְּדַאי לְהִצְטַיֵּד בְּמִטְרִיָּה")
        else:
            s.append(f"צָפוּי גֶּשֶׁם {join_places([f for f, _ in rainy])}. כְּדַאי לְהִצְטַיֵּד בְּמִטְרִיָּה")
    elif maybe:
        s.append(f"בְּדֶרֶךְ כְּלָל יָבֵשׁ, עִם אֶפְשָׁרוּת לְטִפְטוּף {join_places(maybe)}")
    else:
        s.append("לְלֹא גֶּשֶׁם")
    day_feels = [w["feel_min"] for (_, short, _, _, _), w in wins if "לַּיְלָה" not in short and "לֵיל" not in short]
    highs = [w["tmax"] for _, w in wins]
    if day_feels and min(day_feels) <= 6:
        s.append("קַר מְאוֹד, כְּדַאי לְהִתְלַבֵּשׁ חַם")
    elif day_feels and min(day_feels) <= 12:
        s.append("קַר, כְּדַאי מְעִיל")
    elif highs and max(highs) >= 33:
        s.append("חַם מְאוֹד, כְּדַאי לִשְׁתּוֹת הַרְבֵּה")
    return "בְּקִצּוּר: " + ". ".join(s) + "."


def city_text(p, now, th):
    windows, later_days = city_windows(p, now)
    wins = []
    for wdef in windows:
        w = p.window(wdef[3], wdef[4])
        if w:
            wins.append((wdef, w))
    if not wins:
        raise RuntimeError(f"אין נתונים שעתיים ל{p.name}")
    L = [f"{p.name}. {update_header(now)}.", bottom_line(wins, th)]
    group, buf = None, []
    for (g, short, _, _, _), w in wins:
        if g != group:
            if buf:
                L.append(" ".join(buf))
            group, buf = g, [f"{g}:"] if g not in ("הַיּוֹם", "הָעֶרֶב וְהַלַּיְלָה") else []
            if g == "מָחָר":
                buf = [f"מָחָר, {day_name(now.date() + timedelta(days=1))}:"]
            elif g == "שַׁבָּת":
                buf = ["וּבְשַׁבָּת:"]
        buf.append(f"{short}, {window_phrase(w, th)}.")
    if buf:
        L.append(" ".join(buf))
    for d in later_days:
        if p.idx(d) is not None:
            lbl = f"מָחָר, {day_name(d)}" if d == now.date() + timedelta(days=1) else day_label(d)
            L.append(f"{lbl}: {day_phrase(p, d, th)}.")
    return "\n".join(L)


# ---------------------------------------------------------------- ארצי
def region_rain(r, d):
    """כמות: חציון המודלים (עקבי עם פינת החובבים). הסתברות: האנסמבל האירופי."""
    mm = r.model_median("precipitation_sum", d)
    if mm is None:
        mm = r.day(d, "precipitation_sum")
    e = r.ens_day("ecmwf_ifs025", d)
    prob = e["p_rain"] if e else r.day(d, "precipitation_probability_max")
    return mm, prob


def coverage_text(levels, skies):
    n = len(levels)
    rainy = [k for k, lv in levels.items() if lv >= 2]
    heavy = [k for k, lv in levels.items() if lv >= 4]
    maybe = [k for k, lv in levels.items() if lv == 1]
    if rainy:
        s = "גֶּשֶׁם בְּרֹב חֶלְקֵי הָאָרֶץ" if len(rainy) >= n - 1 else "גֶּשֶׁם " + join_places(rainy)
        if heavy:
            s += ", חָזָק בִּמְיֻחָד " + join_places(heavy)
        return s
    sk = list(skies.values())
    s = max(set(sk), key=sk.count) + " בְּרֹב הָאָרֶץ"
    if maybe:
        s += ", עִם אֶפְשָׁרוּת לְגֶשֶׁם מְקוֹמִי " + join_places(maybe)
    return s


def day_levels(regions, d, th):
    levels, skies = {}, {}
    for r in regions:
        if r.idx(d) is None:
            continue
        mm, prob = region_rain(r, d)
        levels[r.name] = rain_cat_day(mm, prob, th)
        skies[r.name] = sky_text(r.day(d, "weather_code"))
    return levels, skies


def day_overview(regions, d, th):
    levels, skies = day_levels(regions, d, th)
    if not levels:
        return None
    s = coverage_text(levels, skies) + "."
    amounts = []
    for r in regions:
        if levels.get(r.name, 0) >= 3:
            mm, _ = region_rain(r, d)
            amounts.append(f"{r.short} {num(mm)}")
    if amounts:
        s += f" כַּמֻּיּוֹת צְפוּיוֹת, בְּ{MM}: " + ", ".join(amounts) + "."
    temps = [f"{r.short} {num(r.day(d, 'temperature_2m_max'))}" for r in regions if r.idx(d) is not None]
    s += " טֶמְפֶּרָטוּרוֹת מְרַבִּיּוֹת: " + ", ".join(temps) + "."
    winds = [r.short for r in regions if r.day(d, "wind_gusts_10m_max") >= th["strong_gusts_kmh"]]
    if winds:
        s += " רוּחוֹת חֲזָקוֹת " + join_places(winds) + "."
    return s


def night_text(regions, start, th):
    end = at(start.date() + timedelta(days=1), 7) if start.hour >= 7 else at(start.date(), 7)
    stats = {}
    for r in regions:
        w = r.window(start, end)
        if w:
            stats[r] = w
    if not stats:
        return None
    levels = {r.name: rain_cat_window(w) for r, w in stats.items()}
    skies = {r.name: sky_text(w["code"]) for r, w in stats.items()}
    parts = [coverage_text(levels, skies)]
    storms = [r.name for r, w in stats.items() if w["storm"] and w["prob"] >= 40]
    if storms:
        parts.append("יִתָּכְנוּ סוּפוֹת רְעָמִים " + join_places(storms))
    cold = min(stats.items(), key=lambda kv: kv[1]["tmin"])
    parts.append(f"הַטֶּמְפֶּרָטוּרָה הַנְּמוּכָה בְּיוֹתֵר {cold[0].short}, {num(cold[1]['tmin'])} {DEG}")
    return ". ".join(parts) + "."


def detect_alerts(regions, today, th):
    groups = {}
    for off, lbl in ((0, "הַיּוֹם"), (1, "מָחָר")):
        d = today + timedelta(days=off)
        for r in regions:
            if r.idx(d) is None:
                continue
            mm = max(r.day(d, "precipitation_sum"), r.model_median("precipitation_sum", d) or 0)
            tmax, tmin = r.day(d, "temperature_2m_max", 20), r.day(d, "temperature_2m_min", 10)
            gust = r.day(d, "wind_gusts_10m_max")
            checks = [
                ("snow", r.day(d, "snowfall_sum") > 0.5, 0),
                ("vheavy", mm >= th["very_heavy_rain_mm"], mm),
                ("heavy", th["heavy_rain_mm"] <= mm < th["very_heavy_rain_mm"], mm),
                ("storm", r.day(d, "weather_code") >= 95 and r.day(d, "precipitation_probability_max") >= 50, 0),
                ("wind", gust >= th["strong_gusts_kmh"], gust),
                ("xheat", tmax >= th["extreme_heat_c"], tmax),
                ("heat", th["heat_c"] <= tmax < th["extreme_heat_c"], tmax),
                ("cold", tmin <= th["cold_min_c"], tmin),
            ]
            for kind, hit, val in checks:
                if hit:
                    groups.setdefault((off, lbl, kind), []).append((r.name, val))
    alerts = []
    for (off, lbl, kind), items in sorted(groups.items(), key=lambda kv: kv[0][0]):
        places = join_places(n for n, _ in items)
        vals = [v for _, v in items]
        alerts.append({
            "snow": f"{lbl} יִתָּכֵן שֶׁלֶג {places}",
            "vheavy": f"{lbl} צָפוּי גֶּשֶׁם כָּבֵד מְאוֹד {places}, עִם חֲשָׁשׁ לַהֲצָפוֹת",
            "heavy": f"{lbl} צָפוּי גֶּשֶׁם חָזָק {places}",
            "storm": f"{lbl} צְפוּיוֹת סוּפוֹת רְעָמִים {places}",
            "wind": f"{lbl} צְפוּיוֹת רוּחוֹת חֲזָקוֹת {places}, עִם מַשָּׁבִים {UNTIL} {num(max(vals))} {KMH}",
            "xheat": f"{lbl} צָפוּי עֹמֶס חוֹם כָּבֵד {places}, {UNTIL} {num(max(vals))} {DEG}",
            "heat": f"{lbl} צָפוּי חַם מְאוֹד {places}, {UNTIL} {num(max(vals))} {DEG}",
            "cold": f"{lbl} צָפוּי קַר מְאוֹד {places}, {UNTIL} {num(min(vals))} {DEG}",
        }[kind])
    return alerts


def national_text(regions, now, th, alerts):
    today = now.date()
    tmr = today + timedelta(days=1)
    L = [f"מֶזֶג הָאֲוִיר לְכָל הָאָרֶץ. {update_header(now)}."]
    if alerts:
        L.append("שִׂימוּ לֵב. " + ". ".join(alerts) + ".")
    friday_morning = heb_day(today) == 5 and now.hour < 14
    if now.hour < 12:
        o = day_overview(regions, today, th)
        if o:
            L.append(f"הַיּוֹם: {o}")
        n = night_text(regions, at(today, 19), th)
        if n:
            L.append(("בְּלֵיל שַׁבָּת: " if friday_morning else "בַּלַּיְלָה: ") + n)
        o = day_overview(regions, tmr, th)
        if o:
            L.append(f"{'בְּשַׁבָּת' if friday_morning else 'מָחָר, ' + day_name(tmr)}: {o}")
        later = [today + timedelta(days=2)]
    else:
        n = night_text(regions, now.replace(minute=0, second=0, microsecond=0), th)
        if n:
            L.append(f"הַלַּיְלָה: {n}")
        o = day_overview(regions, tmr, th)
        if o:
            L.append(f"מָחָר, {day_name(tmr)}: {o}")
        later = [today + timedelta(days=2), today + timedelta(days=3)]
    trend = []
    for d in later:
        levels, skies = day_levels(regions, d, th)
        if levels:
            trend.append(f"{day_label(d)}: {coverage_text(levels, skies)}")
    if trend:
        L.append("בְּהֶמְשֵׁךְ. " + ". ".join(trend) + ".")
    L.append("זוֹ הָיְתָה הַתַּחֲזִית הַכְּלָלִית. לַתַּחֲזִית לָעִיר שֶׁלָּכֶם, הַקִּישׁוּ 2. לַשָּׁבוּעַ הַקָּרוֹב, הַקִּישׁוּ 3.")
    return "\n".join(L)


# ---------------------------------------------------------------- שבוע ושבת
def _uncertain(regions, d):
    """האם התחזית ליום הזה עדיין לא יציבה (אנסמבל חלוק או מודלים רחוקים זה מזה)."""
    for r in regions:
        e = r.ens_day("ecmwf_ifs025", d)
        if e and 30 <= e["p_rain"] <= 70:
            return True
        vals = [v for _, v in r.model_vals("precipitation_sum", d)]
        if len(vals) >= 3 and statistics.median(vals) >= 2 and max(vals) - min(vals) >= 10:
            return True
    return False


def week_day_lines(regions, cities_by_name, week_cities, today, th, days):
    lines, rainy_days, uncertain_days = [], [], []
    for k in days:
        d = today + timedelta(days=k)
        levels, skies = day_levels(regions, d, th)
        if not levels:
            continue
        s = f"{'מָחָר' if k == 1 else day_label(d)}: {coverage_text(levels, skies)}"
        temps = [f"{bet(c)} {num(cities_by_name[c].day(d, 'temperature_2m_max'))}"
                 for c in week_cities if c in cities_by_name and cities_by_name[c].idx(d) is not None]
        if temps:
            s += ". " + join_places(temps) + f" {DEG}"
        if sum(lv >= 2 for lv in levels.values()) >= 3:
            rainy_days.append(d)
        if k >= 3 and _uncertain(regions, d):
            s += ". הַתַּחֲזִית לַיּוֹם הַזֶּה עֲדַיִן לֹא יַצִּיבָה"
            uncertain_days.append(d)
        lines.append(s + ".")
    return lines, rainy_days, uncertain_days


def week_headline(regions, cities_by_name, week_cities, today, rainy_days, th):
    if len(rainy_days) >= 4:
        s = "שָׁבוּעַ חָרְפִּי, עִם גֶּשֶׁם בְּרֹב הַיָּמִים"
    elif rainy_days:
        s = "גֶּשֶׁם צָפוּי " + join_places([day_label(d) for d in rainy_days]) + ", וּבִשְׁאָר הַיָּמִים יָבֵשׁ"
    else:
        hot = any(r.day(today + timedelta(days=k), "temperature_2m_max") >= th["heat_c"]
                  for r in regions for k in range(1, 7))
        s = "שָׁבוּעַ חַם וְיָבֵשׁ" if hot else "שָׁבוּעַ יָבֵשׁ"
    ref = cities_by_name.get(week_cities[0]) if week_cities else None
    if ref:
        first = ref.day(today + timedelta(days=1), "temperature_2m_max")
        tail = [ref.day(today + timedelta(days=k), "temperature_2m_max") for k in (5, 6, 7)
                if ref.idx(today + timedelta(days=k)) is not None]
        if tail:
            delta = statistics.mean(tail) - first
            if delta <= -3:
                s += ". לְקַרְאַת סוֹף הַשָּׁבוּעַ צְפוּיָה הִתְקָרְרוּת"
            elif delta >= 3:
                s += ". לְקַרְאַת סוֹף הַשָּׁבוּעַ צְפוּיָה הִתְחַמְּמוּת"
    return s + "."


def shabbat_section(cities_by_name, shabbat_cities, today, th):
    wd = heb_day(today)
    fri = today + timedelta(days=(5 - wd) % 7)
    sat = fri + timedelta(days=1)
    pts = [cities_by_name[c] for c in shabbat_cities if c in cities_by_name]
    if not pts:
        return None
    ref = pts[0]
    ss_f, ss_s = ref.sunset(fri), ref.sunset(sat)
    wins = [
        ("בְּעֶרֶב שַׁבָּת, בִּשְׁעוֹת הַהֲכָנָה", at(fri, 11), ss_f, "max"),
        ("בְּלֵיל שַׁבָּת", ss_f, at(fri, 23, 59), "min"),
        ("בְּשַׁבָּת בַּבֹּקֶר", at(sat, 7), at(sat, 12), "max"),
        ("בְּשַׁבָּת אַחַר הַצָּהֳרַיִם", at(sat, 12), ss_s, "max"),
        ("בְּמוֹצָאֵי שַׁבָּת", ss_s, ss_s + timedelta(hours=3), "min"),
    ]
    L = ["לִקְרַאת שַׁבָּת."]
    for label, s, e, kind in wins:
        stats = [(p, p.window(s, e)) for p in pts]
        stats = [(p, w) for p, w in stats if w]
        if not stats:
            continue
        rain = [(p, rain_cat_window(w)) for p, w in stats]
        wet = [bet(p.name) for p, c in rain if c >= 2]
        maybe = [bet(p.name) for p, c in rain if c == 1]
        if len(wet) == len(stats):
            desc = "גֶּשֶׁם בְּכָל הָאֵזוֹרִים"
        elif wet:
            desc = "גֶּשֶׁם " + join_places(wet)
            if maybe:
                desc += ", וְאֶפְשָׁרוּת לְטִפְטוּף " + join_places(maybe)
        elif maybe:
            desc = "בְּדֶרֶךְ כְּלָל יָבֵשׁ, עִם אֶפְשָׁרוּת לְטִפְטוּף " + join_places(maybe)
        else:
            sk = [sky_text(w["code"]) for _, w in stats]
            desc = "יָבֵשׁ, " + max(set(sk), key=sk.count)
        temps = [f"{bet(p.name)} {num(w['tmin'] if kind == 'min' else w['tmax'])}" for p, w in stats[:2]]
        L.append(f"{label}: {desc}. " + join_places(temps) + f" {DEG}.")
    return " ".join(L)


def week_text(regions, cities, cfg, now, th):
    today = now.date()
    by_name = {c.name: c for c in cities}
    wcs = cfg.get("week_cities", [])
    wd = heb_day(today)
    lines, rainy, unsure = week_day_lines(regions, by_name, wcs, today, th, range(1, 8))
    L = [f"הַשָּׁבוּעַ הַקָּרוֹב. {update_header(now)}."]
    if (wd == 4 and now.hour >= 12) or (wd == 5 and now.hour < 14):
        sh = shabbat_section(by_name, cfg.get("shabbat_cities", []), today, th)
        if sh:
            L.append(sh)
            L.append("וְעַכְשָׁו, הַשָּׁבוּעַ כֻּלּוֹ.")
    L.append("בְּקִצּוּר: " + week_headline(regions, by_name, wcs, today, rainy, th))
    L.extend(lines)
    return "\n".join(L)


def motzash_text(regions, cities, cfg, now, th):
    """פינת הדגל: מבט לשבוע."""
    today = now.date()
    by_name = {c.name: c for c in cities}
    wcs = cfg.get("week_cities", [])
    lines, rainy, unsure = week_day_lines(regions, by_name, wcs, today, th, range(1, 8))
    L = [f"מַבָּט לַשָּׁבוּעַ. {update_header(now)}. שָׁבוּעַ טוֹב.",
         "הַשָּׁבוּעַ בְּמִשְׁפָּט אֶחָד: " + week_headline(regions, by_name, wcs, today, rainy, th),
         "וְעַכְשָׁו, יוֹם אַחַר יוֹם."]
    L.extend(lines)
    sig = interesting_signals(regions, today, th)
    if sig:
        L.append("מָה מְעַנְיֵן הַשָּׁבוּעַ. " + " ".join(sig))
    if unsure:
        L.append("מָה עוֹד לֹא בָּרוּר: הַתַּחֲזִית " + join_places([day_label(d) for d in unsure])
                 + " עֲדַיִן מִשְׁתַּנָּה בֵּין הַמּוֹדֶלִים. נַמְשִׁיךְ לַעֲקֹב, וְנְעַדְכֵּן כָּאן בְּמֶשֶׁךְ הַשָּׁבוּעַ.")
    else:
        L.append("הַמּוֹדֶלִים מַסְכִּימִים בֵּינֵיהֶם יַחֲסִית, כָּךְ שֶׁהַתַּחֲזִית לַשָּׁבוּעַ יַצִּיבָה.")
    L.append("לְנִתּוּחַ הַמּוֹדֶלִים הַמָּלֵא, הַקִּישׁוּ 4 בַּתַּפְרִיט הָרָאשִׁי. שָׁבוּעַ טוֹב וּמְבֹרָךְ.")
    return "\n".join(L)


def interesting_signals(regions, today, th):
    out = []
    for k in range(1, 8):
        d = today + timedelta(days=k)
        heavy = []
        for r in regions:
            e = r.ens_day("ecmwf_ifs025", d)
            if e and e["p20"] >= 30:
                heavy.append((r, e["p20"]))
        if heavy:
            r, p = max(heavy, key=lambda x: x[1])
            out.append(f"{day_label(d)} יֵשׁ פּוֹטֶנְצְיָאל לְגֶשֶׁם חָזָק: {num(5 * round(p / 5))} {PERCENT} מֵהַתַּרְחִישִׁים "
                       f"בָּאַנְסַמְבֶּל הָאֵירוֹפִּי מְבִיאִים יוֹתֵר מֵעֶשְׂרִים {MM} {r.short}.")
        for r in regions:
            e = r.ens_day("ecmwf_ifs025", d)
            if e and e["p_snow"] >= 10:
                out.append(f"{day_label(d)}: סִכּוּי לְשֶׁלֶג {r.short}, {num(5 * round(e['p_snow'] / 5))} {PERCENT} "
                           "מֵהַתַּרְחִישִׁים. זוֹ עֲדַיִן הַעֲרָכָה, וְנְעַדְכֵּן.")
        hot = [r.short for r in regions if r.day(d, "temperature_2m_max") >= th["heat_c"]]
        if hot and len(hot) >= 2:
            out.append(f"{day_label(d)} צָפוּי חַם מְאוֹד " + join_places(hot) + ".")
        windy = [r.short for r in regions if r.day(d, "wind_gusts_10m_max") >= th["strong_gusts_kmh"] + 10]
        if windy:
            out.append(f"{day_label(d)} יִתָּכְנוּ רוּחוֹת חֲזָקוֹת " + join_places(windy) + ".")
    return out[:5]


# ---------------------------------------------------------------- חדר המודלים
def pct(p):
    return num(5 * round(p / 5))


def agreement(vals):
    spread = max(vals) - min(vals)
    ref = max(statistics.mean(vals), 3)
    if spread <= 3 or spread / ref < 0.5:
        return "גְּבוֹהָה"
    if spread / ref < 1.2:
        return "בֵּינוֹנִית"
    return "נְמוּכָה"


def models_snapshot(regions, focus, today):
    snap = {}
    for r in regions:
        if r.name not in focus:
            continue
        per = {}
        for k in range(0, 5):
            d = today + timedelta(days=k)
            m = r.model_median("precipitation_sum", d)
            if m is not None:
                per[d.isoformat()] = round(m, 1)
        snap[r.short] = per
    return snap


def models_text(regions, now, th, model_names, focus, prev_snap):
    today = now.date()
    if not regions[0].md:
        return ("חֲדַר הַמּוֹדֶלִים. נְתוּנֵי הַמּוֹדֶלִים אֵינָם זְמִינִים כָּרֶגַע. "
                "נָשׁוּב לְכָאן בָּעִדְכּוּן הַבָּא. תּוֹדָה שֶׁהֶאֱזַנְתֶּם.")
    fr = [r for r in regions if r.name in focus] or regions
    L = [f"חֲדַר הַמּוֹדֶלִים, לְחוֹבְבֵי מֶזֶג הָאֲוִיר. {update_header(now)}.",
         f"הַיּוֹם נִבְחֲנוּ {len(model_names)} מוֹדֶלִים: " + join_places(model_names.values())
         + ", וְהָאַנְסַמְבְּלִים הָאֵירוֹפִּי וְהָאֲמֵרִיקָאִי."]

    start = 0 if now.hour < 12 else 1
    rain_days = []
    for k in range(start, start + 4):
        d = today + timedelta(days=k)
        if any(max([v for _, v in r.model_vals("precipitation_sum", d)] or [0]) >= 2 for r in fr):
            rain_days.append(d)
    if not rain_days:
        L.append("בְּאַרְבָּעַת הַיָּמִים הַקְּרוֹבִים כָּל הַמּוֹדֶלִים צוֹפִים מֶזֶג אֲוִיר יָבֵשׁ בָּאֵזוֹרִים הַמֶּרְכָּזִיִּים.")
    for d in rain_days[:3]:
        L.append(f"{day_from(d, today)}{', ' + day_name(d) if d - today <= timedelta(days=1) else ''}.")
        for r in fr:
            mv = r.model_vals("precipitation_sum", d)
            if not mv or max(v for _, v in mv) < 2:
                continue
            vals = [v for _, v in mv]
            wet = max(mv, key=lambda x: x[1])
            dry = min(mv, key=lambda x: x[1])
            s = (f"{r.name}: בֵּין {num(min(vals))} לְ{num(max(vals))} {MM}. "
                 f"הָרָטֹב בְּיוֹתֵר הוּא {wet[0]}, וְהַיָּבֵשׁ בְּיוֹתֵר {dry[0]}. "
                 f"הַהַסְכָּמָה {agreement(vals)}.")
            e = r.ens_day("ecmwf_ifs025", d)
            g = r.ens_day("gfs025", d)
            if e and e["p_rain"] < 5:
                s += " בָּאַנְסַמְבֶּל הָאֵירוֹפִּי כִּמְעַט אַף תַּרְחִישׁ לֹא מֵבִיא גֶּשֶׁם."
            elif e:
                s += (f" בָּאַנְסַמְבֶּל הָאֵירוֹפִּי, {pct(e['p_rain'])} {PERCENT} מֵהַתַּרְחִישִׁים מְבִיאִים גֶּשֶׁם"
                      + (f", וְ{pct(e['p10'])} {PERCENT} יוֹתֵר מֵעֶשֶׂר {MM}" if e["p10"] >= 10 else "") + ".")
            if g and e and abs(g["p_rain"] - e["p_rain"]) >= 30:
                s += f" בָּאַנְסַמְבֶּל הָאֲמֵרִיקָאִי הַתְּמוּנָה שׁוֹנָה: {pct(g['p_rain'])} {PERCENT}."
            L.append(s)

    # השוואה לעדכון הקודם
    changes = []
    if prev_snap:
        for r in fr:
            old = prev_snap.get("rain", {}).get(r.short, {})
            for k in range(0, 4):
                d = today + timedelta(days=k)
                new = r.model_median("precipitation_sum", d)
                o = old.get(d.isoformat())
                if new is None or o is None:
                    continue
                if abs(new - o) >= max(5, 0.4 * max(new, o)):
                    verb = "הֶעֱלוּ" if new > o else "הוֹרִידוּ"
                    changes.append(f"{r.short} {day_from(d, today)}, הַמּוֹדֶלִים {verb} אֶת תַּחֲזִית הַגֶּשֶׁם "
                                   f"מִ{num(o)} לְ{num(new)} {MM}")
    if changes:
        L.append("מָה הִשְׁתַּנָּה מֵהָעִדְכּוּן הַקּוֹדֵם: " + ". ".join(changes[:4]) + ".")
    elif prev_snap:
        L.append("לְעֻמַּת הָעִדְכּוּן הַקּוֹדֵם, אֵין שִׁנּוּי מַשְׁמָעוּתִי בְּתַחֲזִית הַגֶּשֶׁם שֶׁל הַמּוֹדֶלִים.")

    # טמפרטורות: רק כשיש פער אמיתי
    gaps = []
    for k in range(start, start + 3):
        d = today + timedelta(days=k)
        for r in fr[:2]:
            t = [v for _, v in r.model_vals("temperature_2m_max", d)]
            if len(t) >= 3 and max(t) - min(t) >= 3:
                gaps.append(f"{r.short} {day_from(d, today)}: {trange(min(t), max(t))}")
    if gaps:
        L.append("פְּעָרִים בַּטֶּמְפֶּרָטוּרָה בֵּין הַמּוֹדֶלִים: " + ". ".join(gaps[:4]) + ".")
    else:
        L.append("עַל הַטֶּמְפֶּרָטוּרוֹת הַמּוֹדֶלִים מַסְכִּימִים, עִם פַּעַר שֶׁל עַד שָׁלוֹשׁ מַעֲלוֹת.")

    # שאר השבוע
    sig = []
    for k in range(start + 4, 8):
        d = today + timedelta(days=k)
        rain_r, snow_r = [], []
        for r in regions:
            rains = [v for _, v in r.model_vals("precipitation_sum", d)]
            snows = [v for _, v in r.model_vals("snowfall_sum", d)]
            if rains and sum(v >= 5 for v in rains) >= max(2, (len(rains) + 1) // 2):
                rain_r.append(r.short)
            if snows and sum(v >= 1 for v in snows) >= 2:
                snow_r.append(r.short)
        if rain_r:
            sig.append(f"{day_label(d)}, רֹב הַמּוֹדֶלִים מְבִיאִים גֶּשֶׁם מַשְׁמָעוּתִי " + join_places(rain_r))
        if snow_r:
            sig.append(f"{day_label(d)}, חֵלֶק מֵהַמּוֹדֶלִים מַרְאִים שֶׁלֶג " + join_places(snow_r))
    if sig:
        L.append("וּלְהֶמְשֵׁךְ הַשָּׁבוּעַ, בִּזְהִירוּת, כִּי זֶה טְוָח רָחוֹק יוֹתֵר: " + ". ".join(sig) + ".")

    totals = []
    for r in fr:
        per_model = {}
        for k in range(0, 8):
            for n, v in r.model_vals("precipitation_sum", today + timedelta(days=k)):
                per_model[n] = per_model.get(n, 0) + v
        if per_model:
            med = statistics.median(per_model.values())
            if med >= 2:
                totals.append(f"{r.short} {num(med)}")
    if totals:
        L.append(f"כַּמּוּת הַגֶּשֶׁם הַמִּצְטַבֶּרֶת לַשָּׁבוּעַ, לְפִי חֲצִיּוֹן הַמּוֹדֶלִים, בְּ{MM}: " + ", ".join(totals) + ".")
    L.append("הַנְּתוּנִים מִשֵּׁרוּת אוֹפֶּן מֶטֶאוֹ, עַל בָּסִיס הַמּוֹדֶלִים שֶׁל הַשֵּׁרוּתִים הַמֶּטֶאוֹרוֹלוֹגִיִּים. "
             "תּוֹדָה שֶׁהֶאֱזַנְתֶּם.")
    return "\n".join(L)


# ---------------------------------------------------------------- תפריטים (הודעות קבועות)
def menu_texts(cfg):
    root = ("שָׁלוֹם וּבְרוּכִים הַבָּאִים לְקַו מֶזֶג הָאֲוִיר. "
            "לַתַּחֲזִית הַכְּלָלִית, הַקִּישׁוּ 1, אוֹ פָּשׁוּט הַמְתִּינוּ. "
            "לַתַּחֲזִית לָעִיר שֶׁלָּכֶם, הַקִּישׁוּ 2. "
            "לַשָּׁבוּעַ הַקָּרוֹב וְלַשַּׁבָּת, הַקִּישׁוּ 3. "
            "וּלְחוֹבְבֵי מֶזֶג הָאֲוִיר, הַקִּישׁוּ 4.")
    out = {"": root}
    regions_menu = "בַּחֲרוּ אֵזוֹר. " + " ".join(
        f"{m['name']}, הַקִּישׁוּ {m['key']}." for m in cfg["city_menus"])
    out["2"] = regions_menu
    for m in cfg["city_menus"]:
        out[f"2/{m['key']}"] = "בַּחֲרוּ עִיר, וְהַקִּישׁוּ אֶת הַמִּסְפָּר שֶׁלָּהּ. " + " ".join(
            f"{c['name']}, {c['key']}." for c in m["cities"])
    return out


def all_city_cfgs(cfg):
    out = []
    for m in cfg["city_menus"]:
        for c in m["cities"]:
            out.append({**c, "path": f"{cfg['yemot']['cities_root']}/{m['key']}/{c['key']}"})
    return out


__all__ = ["city_text", "national_text", "week_text", "motzash_text", "models_text", "detect_alerts",
           "models_snapshot", "menu_texts", "all_city_cfgs", "bet", "with_vav"]
