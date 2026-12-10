# -*- coding: utf-8 -*-
"""בדיקות לוח הזמנים והגנת השבת. הרצה: python tests/test_schedule.py"""
import json
import os
import sys
from datetime import datetime, timedelta

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from wx.schedule import HolyCalendar, due_slot  # noqa: E402

CFG = json.load(open(os.path.join(os.path.dirname(__file__), "..", "config.json"), encoding="utf-8"))
SUNSET = {0: (16, 37), 1: (16, 37)}


def sunset(d):
    return datetime(d.year, d.month, d.day, 16, 37)


def T(s):
    return datetime.fromisoformat(s)


def check(name, got, want):
    ok = (got[0].isoformat(timespec="minutes") if got else None) == want if not isinstance(want, tuple) else got == want
    print(("OK   " if ok else "FAIL ") + name, "->", got)
    return ok


def main():
    # 2026-12: יום ד 9.12, ה 10.12, ו 11.12, ש 12.12. חג דמה ב-15.12 (יום ג)
    cal = HolyCalendar(sunset, ["2026-12-15"], CFG["shabbat_guard"])
    pub = lambda *xs: [x for x in xs]  # noqa: E731
    res = []
    res.append(check("רביעי 17:10, לא פורסם", due_slot(T("2026-12-09T17:10"), CFG, cal, [], False, None), "2026-12-09T17:00"))
    res.append(check("רביעי 17:40, כבר פורסם", due_slot(T("2026-12-09T17:40"), CFG, cal, pub("2026-12-09T17:00"), False, T("2026-12-09T17:10")), None))
    res.append(check("רביעי 20:30, איחור של 3.5 שעות - עדיין מפרסם", due_slot(T("2026-12-09T20:30"), CFG, cal, [], False, T("2026-12-09T06:35")), "2026-12-09T17:00"))
    res.append(check("רביעי 02:00 בלילה, איחור של 9 שעות - עדיין מפרסם", due_slot(T("2026-12-10T02:00"), CFG, cal, [], False, T("2026-12-09T11:22")), "2026-12-09T17:00"))
    res.append(check("חמישי 06:40, עדכון בוקר חורפי", due_slot(T("2026-12-10T06:40"), CFG, cal, pub("2026-12-09T17:00"), False, T("2026-12-09T17:05")), "2026-12-10T06:30"))
    res.append(check("שישי 06:35", due_slot(T("2026-12-11T06:35"), CFG, cal, [], False, T("2026-12-10T17:05")), "2026-12-11T06:30"))
    res.append(check("שישי 16:10 - כניסת שבת, חסום", due_slot(T("2026-12-11T16:10"), CFG, cal, [], False, T("2026-12-10T17:05")), None))
    res.append(check("שבת 12:00 - חסום", due_slot(T("2026-12-12T12:00"), CFG, cal, [], False, T("2026-12-11T06:35")), None))
    res.append(check("מוצ\"ש 17:35 - מחכים ל-21:30", due_slot(T("2026-12-12T17:35"), CFG, cal, [], False, T("2026-12-11T06:35")), None))
    res.append(check("מוצ\"ש 21:31", due_slot(T("2026-12-12T21:31"), CFG, cal, [], False, T("2026-12-11T06:35")), "2026-12-12T21:30"))
    res.append(check("ערב חג (שני) - עדכון לפני הכניסה", due_slot(T("2026-12-14T15:00"), CFG, cal, pub("2026-12-14T06:30"), False, T("2026-12-14T06:35")), "2026-12-14T14:57"))
    res.append(check("ערב חג 17:00 - חסום", due_slot(T("2026-12-14T17:00"), CFG, cal, [], False, T("2026-12-14T15:00")), None))
    res.append(check("צאת חג (שלישי) 18:10", due_slot(T("2026-12-15T18:10"), CFG, cal, [], False, T("2026-12-14T15:00")), "2026-12-15T17:52"))
    res.append(check("רשת ביטחון: כמעט 24 שעות בלי עדכון", due_slot(T("2026-12-17T16:50"), CFG, cal, [], False, T("2026-12-16T17:00")), "2026-12-17T16:50"))
    res.append(check("תגבור: רביעי 12:05 עם התראות", due_slot(T("2026-12-09T12:05"), CFG, cal, pub("2026-12-09T06:30"), True, T("2026-12-09T06:35")), "2026-12-09T12:00"))
    res.append(check("בלי תגבור: רביעי 12:05", due_slot(T("2026-12-09T12:05"), CFG, cal, pub("2026-12-09T06:30"), False, T("2026-12-09T06:35")), None))
    print("\n" + ("כל הבדיקות עברו" if all(res) else "יש בדיקות שנכשלו"))
    sys.exit(0 if all(res) else 1)


main()
