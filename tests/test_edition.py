# -*- coding: utf-8 -*-
"""בדיקות המהדורה היומית: זמנים, מספרים, כנרת והגייה. בלי רשת."""
import json
import os
import sys
from datetime import date, datetime, timedelta

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import edition as runner  # noqa: E402
from wx import edition  # noqa: E402
from wx.schedule import HolyCalendar  # noqa: E402

cfg = json.load(open(os.path.join(os.path.dirname(__file__), "..", "config.json"), encoding="utf-8"))
sunset = lambda d: datetime(d.year, d.month, d.day, 16, 45)
cal = HolyCalendar(sunset, ["2027-04-22"], cfg["shabbat_guard"])
assert runner.target_for(date(2026, 12, 27), cfg, cal) == (datetime(2026, 12, 27, 19, 0), False)
assert runner.target_for(date(2027, 1, 1), cfg, cal) == (datetime(2027, 1, 1, 8, 0), False)  # שישי
assert runner.target_for(date(2027, 1, 2), cfg, cal) == (datetime(2027, 1, 2, 18, 27), True)
assert runner.target_for(date(2027, 4, 21), cfg, cal) == (datetime(2027, 4, 21, 8, 0), False)  # ערב חג
assert runner.target_for(date(2027, 4, 22), cfg, cal)[1] is True      # צאת חג
assert edition.num(13) == "שְׁלוֹשׁ עֶשְׂרֵה" and edition.num(62, male=True) == "שִׁשִּׁים וּשְׁנַיִם"
assert edition.num(22) == "עֶשְׂרִים וּשְׁתַּיִם"
assert "עֶשְׂרֵה" not in edition.tts_text(edition.num(13))
assert "שִׁשִּׁים וּשְׁנַיִם סַנְטִימֶטְרִים" in edition.kinneret_line((date(2026, 12, 24), -213.62))
assert "נכון ליום חמישי" in edition.kinneret_line((date(2026, 12, 24), -213.62))
print("תקין")
dry = [{"avg": 15, "mm": 0}] * 4
cold = [{"avg": 10, "mm": 0}] * 4
wet = [{"avg": 15, "mm": 25}] * 4
even = date.fromordinal(739000)
assert edition.quote_for(dry, dry, even) is None
assert edition.quote_for(cold, dry, even) in edition.TURN
assert edition.quote_for(wet, dry, even) in edition.RAIN
assert edition.quote_for(wet, dry, even + timedelta(days=1)) is None
print("ציטוטים תקינים")
from wx import checker
a = '{"takes":[{"take":1,"errors":[{"time":"0:01"}]},{"take":2,"errors":[]},{"take":3,"errors":[]}],"best":3}'
assert checker.parse("```json\n" + a + "\n```", 3)[1] == 2
print("בחירת גרסה תקינה")
from wx import ear
want = "בירושלים אַחַת עֶשְׂרֵה מַעֲלוֹת, במרכז חֲמֵשׁ עֶשְׂרֵה, בצפון עֶשֶׂר, ובדרום שְׁתֵּים עֶשְׂרֵה."
assert ear.compare(want, "בירושלים אחת עשרה מעלות, במרכז חמש עשרה, בצפון עשר ובדרום שתים עשרה.") == []
assert len(ear.compare(want, "בירושלים אחת עשר מעלות, במרכז חמש עשרה, בצפון עשר ובדרום שתים עשרה.")) == 1
assert ear.compare(want, "בירושלים אחת עשרה מעלות, במרכז חמש עשרה.")  # דילוג
print("בדיקת מספרים תקינה")
assert ear.word_changes("יום ראשון רגוע. יום שני גשם.", "יום ראשון רגוע. תודה. יום שני גשם.")
assert not ear.word_changes("יום שני: לִבְשׁוּ חם.", "יום שני, לבשו חם")
print("בדיקת מילים מיותרות תקינה")
assert edition.mm_words(12) == "שְׁנֵים עָשָׂר מִילִימֶטְרִים" and edition.mm_words(1) == "מִילִימֶטֶר אֶחָד"


def fake(days):
    hours = [f"{d}T{h:02d}:00" for d in days for h in range(24)]
    return [{"daily": {"time": days, "temperature_2m_max": [18] * len(days), "temperature_2m_min": [10] * len(days),
                       "precipitation_sum": [2] * len(days), "precipitation_probability_max": [80] * len(days),
                       "wind_gusts_10m_max": [20] * len(days)},
             "hourly": {"time": hours, "temperature_2m": [12] * len(hours), "precipitation": [0] * len(hours),
                        "cloud_cover": [10] * len(hours)}}] * 4


now = datetime(2027, 1, 1, 7, 30)
data = fake([(now.date() + timedelta(days=k)).isoformat() for k in range(-6, 3)])
short = edition.build_holy(cfg["edition"], data, now, [date(2027, 1, 2)], set())
assert "תחזית מזג האוויר לשבת קודש." in short and "\n\nבליל שבת קודש:" in short and "יום ראשון" not in short
assert short.endswith("שבת שלום ובשורות טובות.")
assert "בירושלים אַרְבָּעָה עָשָׂר מִילִימֶטְרִים" in edition.week_summary(data, now)
assert "היום יום שישי, כָּף בֵּית בְּטֵבֵת, ערב שבת קודש, שבת מְבָרְכִים, פָּרָשַׁת שְׁמוֹת. אנחנו כאן" in short
assert edition.erev_shabbat(date(2027, 1, 8)) == ", כָּף טֵית בְּטֵבֵת, ערב שבת קודש, פָּרָשַׁת וָאֵרָא"
assert edition.erev_shabbat(date(2027, 4, 23)) == ", טֵית זַיִן בְּנִיסָן, ערב שבת קודש"  # שבת חול המועד פסח: אין פרשה
assert edition.erev_shabbat(date(2027, 1, 7)) == ""
assert edition.heb_date(date(2027, 7, 30)) == "כָּף הֵא בְּתַמּוּז"
assert edition.erev_shabbat(date(2060, 1, 2)) == ", ערב שבת קודש"  # מחוץ ללוח: לא מנחשים
assert [edition.letters(n) for n in (1, 10, 11, 15, 20, 30)] == ["אָלֶף", "יוּד", "יוּד אָלֶף", "טֵית וָו", "כָּף", "לָמֶד"]
assert "כָּף בֵּט בְּטֵבֵת" in edition.tts_text(short)
with open(edition.HEBDATES_FILE, encoding="utf-8") as f:
    assert all(edition.heb_date(date.fromisoformat(k)) for k in json.load(f))  # לכל חודש יש שם
print("מהדורה קצרה וגשם תקינים")


def week(rows):
    """rows = (מקסימום, מינימום, גשם) לכל יום מהיום והלאה; הגשם יורד בערב."""
    start = date(2026, 12, 29)
    days = [(start + timedelta(days=k)).isoformat() for k in range(len(rows))]
    hours = [f"{d}T{h:02d}:00" for d in days for h in range(24)]
    return [{"daily": {"time": days, "temperature_2m_max": [r[0] for r in rows], "temperature_2m_min": [r[1] for r in rows],
                       "precipitation_sum": [r[2] for r in rows], "precipitation_probability_max": [0] * len(rows),
                       "wind_gusts_10m_max": [20] * len(rows)},
             "hourly": {"time": hours, "temperature_2m": [12] * len(hours), "cloud_cover": [10] * len(hours),
                        "precipitation": [r[2] if h == 20 else 0 for r in rows for h in range(24)]}}] * 4


now = datetime(2026, 12, 29, 18, 30)
text = edition.build(cfg["edition"], week([(18, 10, 0), (18, 10, 0), (18, 10, 0), (20, 10, 0), (18, 10, 0), (16, 8, 0),
                                          (16, 4, 0), (16, 4, 5)]), now, False)
lines = text.split("\n\n")
assert any(p.startswith("מחר, יום רביעי ויום חמישי: ") for p in lines)
assert any(p.startswith("יום שישי: ") for p in lines) and any(p.startswith("יום שבת קודש: ") for p in lines)
both = next(p for p in lines if p.startswith("יום שני ויום שלישי: "))
assert both.count("לִבְשׁוּ חם") == 1 and both.count("בירושלים אַרְבַּע") == 0 and both.count("בירושלים עֶשֶׂר מַעֲלוֹת") == 1
assert "יום שלישי: מזג האוויר דומה, בְּקָרִים קָרִים, " in both and "בוקר קר" not in both
assert text.count("מזג האוויר דומה") == 2  # רק בימים שאוחדו
assert "ביום שלישי: גשם" in both and "ביום שני:" not in both
print("איחוד ימים זהים תקין")


# שעת העלייה מדויקת (30/12/2026 עלה ב-19:20: ההמתנה חושבה לפי שעת ההתחלה, והריצה נעצרה אחרי 45 דקות)
seven = datetime(2026, 12, 30, 19, 0)
assert runner.may_start(datetime(2026, 12, 30, 17, 50), seven, cal) and not runner.may_start(datetime(2026, 12, 30, 17, 49), seven, cal)
motzash = runner.target_for(date(2027, 1, 2), cfg, cal)[0]
assert not runner.may_start(datetime(2027, 1, 2, 17, 34), motzash, cal)  # עדיין שבת
assert runner.may_start(datetime(2027, 1, 2, 17, 35), motzash, cal)
assert runner.seconds_until(seven, lambda: datetime(2026, 12, 30, 18, 43)) == 17 * 60
assert runner.seconds_until(seven, lambda: datetime(2026, 12, 30, 19, 5)) == 0

# הרצה מדומה: ההכנה נמשכת 17 דקות מ-18:26, וההעלאה חייבת להיות ב-19:00 בדיוק
clock_now, sent = [datetime(2026, 12, 30, 18, 43)], []


class FakeLine:
    def __init__(self, *a): pass
    def check_login(self): pass
    def upload_next(self, folder, audio):
        sent.append(clock_now[0])
        return folder


runner.Yemot, runner.STATE = FakeLine, os.devnull
runner.time = type("T", (), {"sleep": staticmethod(lambda s: clock_now.__setitem__(0, clock_now[0] + timedelta(seconds=s))),
                             "time": staticmethod(lambda: 0)})
os.environ.update(EDITION_YEMOT_NUMBER="x", EDITION_YEMOT_PASSWORD="x")
state = {}
runner.upload(cfg, cal, state, (seven, False), lambda: clock_now[0], "x.wav", "בדיקה")
assert sent == [seven] and state["last_date"] == "2026-12-30"

# סבב הפקה שני רק אם נשאר זמן
rounds = []
runner.one_take = lambda c, t, p: rounds.append(p) or p
runner.small_copy = lambda p: p
runner.checker.choose = lambda paths, *a: ([[{"heard": "x"}] for _ in paths], 0, "בדיקה")
runner.ear.check = lambda *a: []
runner.shutil = type("S", (), {"copy": staticmethod(lambda *a: None)})
import tempfile  # noqa: E402
with tempfile.TemporaryDirectory() as tmp:
    for left, expected in ((None, 6), (lambda: 3600, 6), (lambda: 600, 3)):
        rounds.clear()
        runner.gemini_take(cfg, "x", os.path.join(tmp, "last"), left)
        assert len(rounds) == expected, (expected, rounds)
print("שעת עלייה מדויקת תקינה")
