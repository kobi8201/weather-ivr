# -*- coding: utf-8 -*-
"""מתי לעדכן: משבצות קבועות, עדכון בוקר בחורף, תגבור, צאת שבת וחג, והגנת שבת.

העיקרון: כל הרצה בודקת מה המשבצת האחרונה שהגיע זמנה. אם היא עוד לא פורסמה
(ולא עבר יותר מדי זמן) - מפרסמים. כך הרצה שהתעכבה או התפספסה לא גורמת לעדכון שלא עלה.
"""
from datetime import datetime, timedelta

from .util import heb_day


def _hm(d, s):
    h, m = map(int, s.split(":"))
    return datetime.combine(d, datetime.min.time()) + timedelta(hours=h, minutes=m)


class HolyCalendar:
    def __init__(self, sunset_fn, yomtov_iso, guard):
        self.sunset = sunset_fn  # d -> datetime של השקיעה (ירושלים)
        self.yomtov = set(yomtov_iso)
        self.before = timedelta(minutes=guard["minutes_before_sunset"])
        self.after = timedelta(minutes=guard["minutes_after_sunset"])

    def is_holy_day(self, d):
        return heb_day(d) == 6 or d.isoformat() in self.yomtov

    def blocked(self, dt):
        """האם dt נופל בשבת/חג (כולל מרווח ביטחון לפני הכניסה ואחרי היציאה)."""
        d = dt.date()
        if self.is_holy_day(d) and dt < self.sunset(d) + self.after:
            return True
        if self.is_holy_day(d + timedelta(days=1)) and dt >= self.sunset(d) - self.before:
            return True
        return False

    def holy_ends(self, d):
        """זמן היציאה של שבת/חג שמסתיים ביום d (או None)."""
        if self.is_holy_day(d) and not self.is_holy_day(d + timedelta(days=1)):
            return self.sunset(d) + self.after
        return None


def slots_for_day(d, cfg, cal, boost_active):
    sch = cfg["schedule"]
    wd = str(heb_day(d))
    out = {}
    for t in sch["regular"].get(wd, []):
        out[_hm(d, t)] = "regular"
    wm = sch.get("winter_morning", {})
    if wm.get("enabled") and d.month in wm.get("months", []) and wd in wm.get("days", []):
        out[_hm(d, wm["time"])] = "morning"
    if boost_active:
        for t in cfg["boost"]["extra_times"].get(wd, []):
            out.setdefault(_hm(d, t), "boost")
    # צאת שבת / חג: לא לפני היציאה בפועל
    end = cal.holy_ends(d)
    if end:
        after = end + timedelta(minutes=sch.get("after_yomtov_minutes", 75)) - cal.after
        has_later = any(t >= end for t in out)
        if not has_later:
            out[after] = "after_holy"
    # ערב חג באמצע השבוע: עדכון אחרון לפני הכניסה, אם המשבצת הרגילה נחסמת
    if not cal.is_holy_day(d) and cal.is_holy_day(d + timedelta(days=1)) and heb_day(d) != 5:
        last_ok = cal.sunset(d) - cal.before - timedelta(minutes=60)
        if not any(t <= last_ok and not cal.blocked(t) and t.hour >= 12 for t in out):
            out[last_ok] = "pre_holy"
    return {t: k for t, k in out.items() if not cal.blocked(t)}


def due_slot(now, cfg, cal, published, boost_active, last_success):
    """מחזיר (זמן_משבצת, סוג) לפרסום עכשיו, או None."""
    if cal.blocked(now):
        return None
    slots = {}
    for k in (1, 0):
        slots.update(slots_for_day(now.date() - timedelta(days=k), cfg, cal, boost_active))
    past = sorted(t for t in slots if t <= now)
    grace = timedelta(hours=cfg["schedule"].get("grace_hours", 4))
    if past:
        latest = past[-1]
        if latest.isoformat(timespec="minutes") not in published and now - latest <= grace:
            return latest, slots[latest]
    # רשת ביטחון: אם משום מה לא עלה עדכון יותר מ-20 שעות (לא כולל שבת/חג) - מעדכנים עכשיו
    ref = last_success
    for k in (0, 1, 2):
        end = cal.holy_ends(now.date() - timedelta(days=k))
        if end and end <= now and (ref is None or end > ref):
            ref = end
            break
    if ref and now - ref > timedelta(hours=20):
        return now.replace(second=0, microsecond=0), "catch_up"
    return None
