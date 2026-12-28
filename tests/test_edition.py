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
assert runner.target_for(date(2027, 1, 1), cfg, cal) is None          # שישי
assert runner.target_for(date(2027, 1, 2), cfg, cal) == (datetime(2027, 1, 2, 18, 27), True)
assert runner.target_for(date(2027, 4, 21), cfg, cal) is None         # ערב חג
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
