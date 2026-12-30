# -*- coding: utf-8 -*-
"""המהדורה היומית.

  python edition.py            הרצה רגילה (מפעיל אוטומטי): מעלה רק אם enabled ורק בזמן
  python edition.py --test     מפיק טקסט וקול ל-output/edition, בלי להעלות
  python edition.py --text     טקסט בלבד
"""
import argparse
import json
import os
import shutil
import subprocess
import wave
from concurrent.futures import ThreadPoolExecutor
import sys
import time
from datetime import datetime, timedelta

from run import OUT, azure_text, israel_now, make_audio_files
from wx import checker, ear, edition, voice_gemini
from wx import util
from wx.special import fetch_special_days
from wx.data import build_points, fetch_points, fetch_yomtov_dates
from wx.schedule import HolyCalendar
from wx.util import heb_day, log, warn
from wx.yemot import Yemot

HERE = os.path.dirname(os.path.abspath(__file__))
STATE = os.path.join(OUT, "edition_state.json")


def target_for(d, cfg, cal):
    """(זמן העלייה, האם מוצ"ש/חג) ליום d, או None כשאין מהדורה."""
    ec = cfg["edition"]
    if cal.is_holy_day(d):
        if cal.is_holy_day(d + timedelta(days=1)):
            return None
        t = cal.sunset(d) + timedelta(minutes=ec["rabbeinu_tam_minutes"] + ec["after_rabbeinu_tam_minutes"])
        return t.replace(second=0, microsecond=0), True
    if cal.is_holy_day(d + timedelta(days=1)):  # שישי וערב חג: מהדורה קצרה בבוקר
        h, m = map(int, ec["erev_time"].split(":"))
        return datetime(d.year, d.month, d.day, h, m), False
    h, m = map(int, ec["weekday_time"].split(":"))
    return datetime(d.year, d.month, d.day, h, m), False


PREPARE = timedelta(minutes=70)   # מתי מתחילים להכין לפני שעת העלייה (המפעיל בודק כל 20 דקות)
ROUND = timedelta(minutes=20)     # זמן לסבב הפקה ובדיקה נוסף; אם לא נשאר - מסתפקים במה שיש, כדי לא לאחר


def may_start(now, t, cal):
    """האם להתחיל להכין את המהדורה של שעה t. אחרי איחור של יותר מ-3 שעות מוותרים; לא בשבת ובחג."""
    return t - PREPARE <= now <= t + timedelta(hours=3) and not cal.blocked(now)


def seconds_until(t, clock):
    """כמה לחכות עד t, לפי השעה ברגע הזה ולא לפי השעה שבה התחילה ההכנה."""
    return max(0.0, (t - clock()).total_seconds())


def trim_pauses(path, longest):
    """מקצר רק שתיקות ארוכות (מעל longest שניות). לא נוגע בדיבור. אם נכשל - נשאר המקור."""
    if not longest:
        return path
    try:
        exe = shutil.which("ffmpeg")
        if not exe:
            import imageio_ffmpeg
            exe = imageio_ffmpeg.get_ffmpeg_exe()
        out = path[:-4] + "_trim.wav"
        rule = f"silenceremove=stop_periods=-1:stop_duration={longest}:stop_threshold=-40dB:stop_silence={longest}"
        subprocess.run([exe, "-y", "-loglevel", "error", "-i", path, "-af", rule, out], check=True)
        os.replace(out, path)
    except Exception as e:  # noqa: BLE001
        warn("קיצור השתיקות נכשל:", e)
    return path


def slow_down(path, tempo):
    """מאט את ההקלטה בלי לשנות את גובה הקול. אם נכשל - נשארת ההקלטה המקורית."""
    if not tempo or tempo == 1:
        return path
    try:
        exe = shutil.which("ffmpeg")
        if not exe:
            import imageio_ffmpeg
            exe = imageio_ffmpeg.get_ffmpeg_exe()
        out = path[:-4] + "_slow.wav"
        subprocess.run([exe, "-y", "-loglevel", "error", "-i", path, "-filter:a", f"atempo={tempo}", out], check=True)
        os.replace(out, path[:-4] + ".wav")
        return path[:-4] + ".wav"
    except Exception as e:  # noqa: BLE001
        warn("האטה נכשלה, משתמש בקצב המקורי:", e)
        return path


def pace(path, text, sec_per_letter):
    """קצב דיבור קבוע: כל הפקה יוצאת במהירות אחרת, ולכן מיישרים לפי מספר האותיות."""
    if not sec_per_letter:
        return path
    with wave.open(path) as w:
        bps = w.getframerate() * w.getnchannels() * w.getsampwidth()
    seconds = (os.path.getsize(path) - 44) / bps
    letters = sum("א" <= ch <= "ת" for ch in text)
    tempo = max(0.8, min(1.3, seconds / (letters * sec_per_letter)))
    log(f"אורך מקורי {seconds:.0f} שניות, קצב x{tempo:.3f}, אורך סופי {seconds / tempo:.0f}")
    return slow_down(path, round(tempo, 3))


def one_take(cfg, text, path):
    ec = cfg["edition"]
    path = trim_pauses(voice_gemini.synth(edition.tts_text(text), path, ec["voice"]), ec.get("max_pause"))
    return pace(path, text, ec.get("sec_per_letter"))


def small_copy(path):
    """עותק mp3 קטן לבודק, כדי ששלוש גרסאות ייכנסו בבקשה אחת. אם נכשל - נשלח המקור."""
    try:
        exe = shutil.which("ffmpeg")
        if not exe:
            import imageio_ffmpeg
            exe = imageio_ffmpeg.get_ffmpeg_exe()
        out = path[:-4] + "_check.mp3"
        subprocess.run([exe, "-y", "-loglevel", "error", "-i", path, "-b:a", "96k", out], check=True)
        return out
    except Exception as e:  # noqa: BLE001
        warn("אין עותק קטן:", e)
        return path


def gemini_take(cfg, text, base, time_left=None):
    """מפיק כמה גרסאות, הבודק של Gemini שומע את כולן ובוחר את הטובה ביותר. הנוסח לא משתנה."""
    ec, best, failed, began = cfg["edition"], None, None, time.time()
    for r in range(ec.get("check_rounds", 2)):
        if best and time_left and time_left() < ROUND.total_seconds():
            log("אין זמן לסבב נוסף לפני שעת העלייה - ממשיכים עם הגרסה הטובה שיש.")
            break
        paths = []
        with ThreadPoolExecutor(ec.get("takes", 3)) as pool:
            jobs = [pool.submit(one_take, cfg, text, f"{base}{r}{k}.wav") for k in range(ec.get("takes", 3))]
            for job in jobs:
                try:
                    paths.append(job.result())
                except Exception as e:  # noqa: BLE001
                    failed = e
                    warn("הפקה נכשלה:", e)
        if not paths:
            continue
        try:
            errors, k, model = checker.choose([small_copy(p) for p in paths], text, ec.get("check_models", []))
        except Exception as e:  # noqa: BLE001
            warn("אין בדיקת הגייה:", e)
            errors, k, model = [[] for _ in paths], 0, "בלי Gemini"
        # בדיקה שנייה, עצמאית: קול יציב ומספרים. ההאזנה איטית, ולכן רק ב-20 הדקות הראשונות
        errors = [err + ear.check(p, text, time.time() - began < 1200) for p, err in zip(paths, errors)]
        k = min(range(len(paths)), key=lambda i: (len(errors[i]), i != k))
        for i, err in enumerate(errors):
            log(f"גרסה {i + 1}: {checker.report(err)}")
        log(f"נבחרה גרסה {k + 1} ({os.path.basename(paths[k])}), בודק: {model}")
        if best is None or best[1] is None or len(errors[k]) < len(best[1]):
            best = (paths[k], errors[k])
        if len(best[1]) <= ec.get("good_enough", 1):
            break
    if not best:
        raise failed or RuntimeError("לא הופקה אף גרסה")
    shutil.copy(best[0], base + ".wav")
    with open(os.path.join(os.path.dirname(base), "check.txt"), "w", encoding="utf-8") as f:
        f.write(f"נבחר: {os.path.basename(best[0])}\n{checker.report(best[1])}\n")
    return base + ".wav"


def make_voice(cfg, text, base, time_left=None):
    """רק הקול שאושר (Charon). קול גיבוי של מיקרוסופט - רק אם fallback_voice=true."""
    try:
        return gemini_take(cfg, text, base, time_left), "Gemini"
    except Exception as e:  # noqa: BLE001
        warn("Gemini נכשל:", e)
    if not cfg["edition"].get("fallback_voice"):
        return None, None
    v = cfg["voice"]
    ok = make_audio_files([("e", azure_text(text), base + ".mp3")], v["name"], v["rate"], v["pitch"])
    return (base + ".mp3", "Microsoft") if ok else (None, None)


def upload(cfg, cal, state, target, clock, audio, engine):
    ec = cfg["edition"]
    wait = seconds_until(target[0], clock)
    if wait:
        log(f"ממתין {wait / 60:.0f} דקות עד {target[0]:%H:%M}")
        time.sleep(wait)
    now = max(clock(), target[0])
    if cal.blocked(now):
        log("שבת או חג - לא מעלים.")
        return
    # קו נפרד: בלי נפילה לקו הראשי, כדי שלא יעלה בטעות למקום הלא נכון
    prefix = "EDITION_" if ec.get("separate_line") else ""
    number, password = os.environ.get(prefix + "YEMOT_NUMBER"), os.environ.get(prefix + "YEMOT_PASSWORD")
    if not number or not password:
        sys.exit(f"חסרים {prefix}YEMOT_NUMBER / {prefix}YEMOT_PASSWORD")
    if not ec.get("path"):
        sys.exit("לא הוגדרה שלוחה (edition.path) - לא מעלים")
    ym = Yemot(number, password)
    ym.check_login()
    folder = cfg["yemot"]["base"].rstrip("/") + ec["path"].rstrip("/")
    # ימות משמיעה קודם את המספר הגבוה ביותר - מעלים כהודעה חדשה מעל מה שכבר יש (גם אם הועלה ידנית)
    name = ym.upload_next(folder, audio)
    log("עלה:", folder, name, engine)
    state["last_date"] = now.date().isoformat()
    with open(STATE, "w", encoding="utf-8") as f:
        json.dump(state, f)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--test", action="store_true")
    ap.add_argument("--text", action="store_true")
    ap.add_argument("--check", action="store_true", help="בדיקת התחברות לקו, בלי להעלות")
    ap.add_argument("--now", help="לבדיקות: 2027-01-02T18:00")
    ap.add_argument("--publish", help="להעלות קובץ שאושר (בזמן המהדורה)")
    ap.add_argument("--publish-tempo", type=float, help="להאיץ/להאט את הקובץ המאושר לפני ההעלאה")
    args = ap.parse_args()
    with open(os.path.join(HERE, "config.json"), encoding="utf-8") as f:
        cfg = json.load(f)
    ec = cfg["edition"]
    testing = args.test or args.text or bool(args.publish)
    if args.check:
        ym = Yemot(os.environ["EDITION_YEMOT_NUMBER"], os.environ["EDITION_YEMOT_PASSWORD"])
        ym.check_login()
        folder = cfg["yemot"]["base"].rstrip("/") + ec["path"].rstrip("/")
        j = ym.newest(folder)
        log("בדיקת קו תקינה.", folder, "סוג:", (j.get("extIni") or {}).get("type"))
        for x in j.get("files", [])[:8]:
            log("  ", x.get("name"), x.get("mtime"))
        return
    if not ec.get("enabled") and not testing:
        log("המהדורה היומית כבויה (edition.enabled=false).")
        return

    start = ec.get("start_date")
    city = next(c for m in cfg["city_menus"] for c in m["cities"] if c["name"] == "יְרוּשָׁלַיִם")
    fc = fetch_points([city])
    offset = fc[0].get("utc_offset_seconds", 7200)
    now = datetime.fromisoformat(args.now) if args.now else israel_now(offset)

    def clock():
        return israel_now(offset)

    jlm = build_points([city], fc)[0]
    try:
        yomtov = fetch_yomtov_dates(sorted({now.year, (now + timedelta(days=3)).year}))
    except Exception as e:  # noqa: BLE001
        warn("לא הצלחתי לבדוק חגים:", e)
        with open(os.path.join(OUT, "state.json"), encoding="utf-8") as f:
            yomtov = json.load(f).get("yomtov", [])
    cal = HolyCalendar(jlm.sunset, yomtov, cfg["shabbat_guard"])
    try:
        util.SPECIAL.update(fetch_special_days(sorted({now.year, (now + timedelta(days=8)).year})))
    except Exception as e:  # noqa: BLE001
        warn("לא הצלחתי לטעון ימים מיוחדים:", e)

    try:
        with open(STATE, encoding="utf-8") as f:
            state = json.load(f)
    except (OSError, ValueError):
        state = {}
    target = target_for(now.date(), cfg, cal)
    if not testing:
        if start and now.date().isoformat() < start:
            log(f"ההעלאה מתחילה ב-{start}.")
            return
        if not target or state.get("last_date") == now.date().isoformat():
            log("אין מהדורה שמחכה.")
            return
        t = target[0]
        if not may_start(now, t, cal):
            log(f"המהדורה הבאה ב-{t:%H:%M}.")
            return
    if args.publish:
        if not target or cal.blocked(now):
            sys.exit("היום אין מהדורה או שזה זמן שבת/חג - לא מעלים.")
        if state.get("last_date") == now.date().isoformat():
            sys.exit("המהדורה של היום כבר עלתה.")
        if not os.path.isfile(args.publish):
            sys.exit("הקובץ המאושר לא נמצא.")
        if target[0] - now > timedelta(minutes=40):
            sys.exit(f"מוקדם מדי - אפשר להעלות מ-40 דקות לפני {target[0]:%H:%M}.")
        upload(cfg, cal, state, target, clock, slow_down(args.publish, args.publish_tempo), "מאושר")
        return
    if not testing and (ec.get("require_approval") or now.date().isoformat() < ec.get("auto_from", "")):
        log("המהדורה ממתינה לאישור - לא מעלים אוטומטית.")
        return
    motzash = target[1] if target else heb_day(now.date()) == 6

    holy, d = [], now.date() + timedelta(days=1)
    while not cal.is_holy_day(now.date()) and cal.is_holy_day(d):
        holy.append(d)
        d += timedelta(days=1)
    if holy:
        text = edition.build_holy(ec, edition.fetch(), now, holy, cal.yomtov)
    else:
        text = edition.build(ec, edition.fetch(), now, motzash,
                             edition.fetch_kinneret(now.date()) if motzash else None)
    os.makedirs(os.path.join(OUT, "edition"), exist_ok=True)
    with open(os.path.join(OUT, "edition", "last.txt"), "w", encoding="utf-8") as f:
        f.write(text + "\n")
    log(text)
    if args.text:
        return
    audio, engine = make_voice(cfg, text, os.path.join(OUT, "edition", "last"),
                               None if testing else lambda: seconds_until(target[0], clock))
    if args.test:
        log(f"בדיקה בלבד, לא הועלה. קול: {engine}, קובץ: {audio}")
        sys.exit(0 if engine == "Gemini" else 1)
    if not audio:
        sys.exit("אין קול - לא מעלים, העדכון הקודם נשאר בקו.")

    upload(cfg, cal, state, target, clock, audio, engine)


if __name__ == "__main__":
    main()
