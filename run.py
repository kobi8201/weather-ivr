# -*- coding: utf-8 -*-
"""
קו מזג האוויר - הפקה ופרסום אוטומטיים.

  python run.py              הרצה רגילה: בודק אם הגיע זמן עדכון, ואם כן מפיק ומעלה הכל
  python run.py --dry-run    מדפיס את כל הטקסטים, לא מעלה כלום
  python run.py --dry-run --audio   כמו למעלה, וגם יוצר קבצי קול לדוגמה בתיקייה output/sample
  python run.py --force      מפרסם עכשיו גם אם זה לא זמן עדכון (אבל לא בשבת/חג)
  python run.py --setup      מעלה את הודעות התפריטים (פעם אחת, או אחרי שינוי ערים)

עמידות בתקלות:
  * כל פנייה לרשת עם ניסיונות חוזרים.
  * מודלים/אנסמבלים חסרים לא מפילים את העדכון - רק משמיטים את החלק שתלוי בהם.
  * קודם מפיקים את כל הקבצים, ורק אז מעלים. אם הקול נכשל - מעלים טקסט שימות מקריאה.
  * משבצת שלא פורסמה תפורסם בהרצה הבאה (עד grace_hours), ואם עברו 20 שעות בלי עדכון - מעדכנים מיד.
  * לא מפרסמים בשבת ובחג, גם אם ביקשו --force.
"""
import argparse
import asyncio
import json
import os
import re
import sys
import tempfile
from datetime import datetime, timedelta, timezone

from wx import texts
from wx.numbers import spell_numbers
from wx.spelling import full_spelling
from wx.pronounce import pronounce
from wx import util
from wx.special import fetch_special_days
from wx.data import build_points, fetch_ensemble, fetch_models, fetch_points, fetch_yomtov_dates
from wx.schedule import HolyCalendar, due_slot
from wx.util import heb_day, log, warn
from wx.yemot import Yemot

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "output")
STATE = os.path.join(OUT, "state.json")
NIKUD_RE = re.compile("[֑-ׇ]")
BAD_TEXT = re.compile(r"None|nan|\{|\}|\[|\]|inf")


# ---------------------------------------------------------------- מצב
def load_state():
    try:
        with open(STATE, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save_state(st):
    os.makedirs(OUT, exist_ok=True)
    tmp = STATE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(st, f, ensure_ascii=False, indent=1)
    os.replace(tmp, STATE)


def israel_now(offset_seconds):
    return datetime.now(timezone.utc).astimezone(timezone(timedelta(seconds=offset_seconds))).replace(tzinfo=None)


# ---------------------------------------------------------------- קול
def make_audio_files(items, voice, rate, pitch="+0Hz"):
    """items: [(key, text, mp3_path)]. מחזיר את קבוצת המפתחות שהצליחו."""
    try:
        import edge_tts
    except ImportError:
        warn("edge-tts לא מותקן - כל הקבצים יעלו כטקסט")
        return set()

    sem = asyncio.Semaphore(4)
    ok = set()

    async def one(key, text, path):
        async with sem:
            for k in range(3):
                try:
                    await asyncio.wait_for(edge_tts.Communicate(text, voice, rate=rate, pitch=pitch).save(path), timeout=120)
                    if os.path.getsize(path) > 2000:
                        ok.add(key)
                        return
                    raise RuntimeError("קובץ קול קטן מדי")
                except Exception as e:  # noqa: BLE001
                    warn(f"קול נכשל ל-{key} (ניסיון {k + 1}/3): {e}")
                    await asyncio.sleep(3 * (k + 1))

    async def run():
        await asyncio.gather(*(one(*it) for it in items))

    asyncio.run(run())
    return ok


def azure_text(niq):
    """הטקסט לקול של מיקרוסופט (גיבוי) ולהקראת הטקסט של ימות: כתיב מלא + התאמות הגייה."""
    return pronounce(full_spelling(niq))


def make_voice(items, v):
    """items: [(key, טקסט מנוקד, נתיב בלי סיומת)] -> {key: קובץ שמע}.
    מנוע ראשי Phonikud (הטעמה מדויקת), ומה שנכשל - בקול של מיקרוסופט."""
    done = {}
    if v.get("engine", "phonikud") == "phonikud":
        try:
            from wx import voice_pk
            for key, text, base in items:
                try:
                    done[key] = voice_pk.synth(text, base, v.get("pk_voice", "michael"))
                except Exception as e:  # noqa: BLE001
                    warn(f"Phonikud נכשל ל-{key}: {e}")
        except Exception as e:  # noqa: BLE001
            warn("Phonikud לא זמין, עובר לקול של מיקרוסופט:", e)
    rest = [(k, azure_text(t), b + ".mp3") for k, t, b in items if k not in done]
    if rest:
        ok = make_audio_files(rest, v.get("name", "he-IL-AvriNeural"), v.get("rate", "-5%"), v.get("pitch", "+0Hz"))
        done.update({k: p for k, _, p in rest if k in ok})
    return done


def validate(key, text):
    plain = NIKUD_RE.sub("", text)
    if len(plain) < 40:
        raise RuntimeError(f"טקסט קצר מדי ב-{key}")
    if len(plain) > 9000:
        raise RuntimeError(f"טקסט ארוך מדי ב-{key}")
    m = BAD_TEXT.search(plain)
    if m:
        raise RuntimeError(f"ערך חסר בטקסט של {key}: '{m.group(0)}'")
    for n in re.findall(r"\d+", plain):
        if int(n) > 2100:
            raise RuntimeError(f"מספר חשוד ({n}) בטקסט של {key}")


def validate_spoken(key, text):
    """בדיקה לפני הקראה: כל מילה מנוקדת ואין ספרות - כדי שהקול לא יטעה."""
    if re.search(r"\d", text):
        raise RuntimeError(f"נשארו ספרות בטקסט של {key}")
    bare = sorted({w for w in re.findall(r"[א-ת֑-ׇ]+", text)
                   if len(w) > 1 and not NIKUD_RE.search(w)})
    if bare:
        raise RuntimeError(f"מילים בלי ניקוד ב-{key}: {bare[:5]}")


# ---------------------------------------------------------------- הפקה
def live_text(cfg, now, regions, alerts, state):
    pr = state.get("pressure") or {}
    prev = None
    if pr.get("time"):
        age = now - datetime.fromisoformat(pr["time"])
        if timedelta(minutes=40) <= age <= timedelta(hours=6):
            prev = pr.get("value")
    return texts.live_text(regions, now, cfg["thresholds"], cfg["models"], cfg.get("model_focus_regions", []),
                           state.get("snapshot"), alerts, prev)


def produce(cfg, now, regions, cities, alerts, state, only_live=False):
    """מחזיר {נתיב_שלוחה: טקסט}. פינה שנכשלה בהפקה - משמיטים (הקובץ הקודם נשאר בקו)."""
    th, y = cfg["thresholds"], cfg["yemot"]
    out, errors = {}, []

    def safe(key, fn):
        try:
            t = fn()
            validate(key, t)
            niq = spell_numbers(t)
            validate_spoken(key, full_spelling(niq))
            out[key] = niq
        except Exception as e:  # noqa: BLE001
            errors.append(f"{key}: {e}")
            warn("הפקה נכשלה:", key, e)

    if not only_live:
        safe(y["national"], lambda: texts.full_week_text(regions, cities, cfg, now, th, alerts))
    if not only_live:
        for c in cities:
            safe(c.cfg["path"], lambda c=c: texts.city_text(c, now, th))
    if y.get("live"):
        safe(y["live"], lambda: live_text(cfg, now, regions, alerts, state))
    return out, errors


ARCHIVE_NAME = re.compile(r"^(\d{8}_\d{4})\.(wav|tts)$")


def prune_archive(ym, folder, now, keep_days):
    """מוחק מהארכיון רק קבצים בשם תאריך_שעה שישנים מ-keep_days ימים."""
    if not keep_days:
        return
    cutoff = (now - timedelta(days=keep_days)).strftime("%Y%m%d_%H%M")
    for name in ym.list_files(folder):
        m = ARCHIVE_NAME.match(name)
        if m and m.group(1) < cutoff:
            ym.delete(f"{folder}/{name}")


def publish(cfg, files, state, dry_audio_dir=None, stamp=None):
    """files: {נתיב_שלוחה: טקסט} -> מעלה 000.wav (או 000.tts כגיבוי) לכל שלוחה.
    בנוסף שומר עותק של כל עדכון בתיקיית ארכיון (ימות שומרת רק את הגרסה הקודמת)."""
    v = cfg.get("voice", {})
    tmp = dry_audio_dir or tempfile.mkdtemp(prefix="wx")
    items = [(path, text, os.path.join(tmp, f"f{i:03d}")) for i, (path, text) in enumerate(files.items())]
    audio = make_voice(items, v)
    log(f"קול: {len(audio)} מתוך {len(items)} קבצים הצליחו")
    if dry_audio_dir:
        return True

    number, password = os.environ.get("YEMOT_NUMBER"), os.environ.get("YEMOT_PASSWORD")
    if not number or not password:
        sys.exit("חסרים YEMOT_NUMBER / YEMOT_PASSWORD")
    ym = Yemot(number, password)
    ym.check_login()
    base = cfg["yemot"]["base"].rstrip("/")
    kinds = state.setdefault("kinds", {})
    archive = cfg["yemot"].get("archive")
    keep_days = cfg["yemot"].get("archive_days", 7)
    tag = (stamp or datetime.now()).strftime("%Y%m%d_%H%M")
    failed = []
    for path, text, _ in items:
        ext = base + path.rstrip("/")
        try:
            if path in audio:
                ym.upload_audio(f"{ext}/000.wav", audio[path])
                if kinds.get(path) != "wav":
                    ym.delete(f"{ext}/000.tts")
                kinds[path] = "wav"
            else:
                ym.upload_text(f"{ext}/000.tts", azure_text(text).replace("\n", " "))
                ym.delete(f"{ext}/000.wav")
                kinds[path] = "tts"
            log("עלה:", ext)
        except Exception as e:  # noqa: BLE001
            failed.append(path)
            warn("העלאה נכשלה:", ext, e)
            continue
        if archive:  # עותק לארכיון - כישלון כאן לא פוגע בעדכון עצמו
            arc = ext if archive == "same" else base + "/" + archive.strip("/") + path.rstrip("/")
            try:
                if path in audio:
                    ym.upload_audio(f"{arc}/{tag}.wav", audio[path])
                else:
                    ym.upload_text(f"{arc}/{tag}.tts", azure_text(text).replace("\n", " "))
            except Exception as e:  # noqa: BLE001
                warn("שמירה בארכיון נכשלה:", arc, e)
            prune_archive(ym, arc, stamp or datetime.now(), keep_days)
    if failed:
        warn(f"{len(failed)} שלוחות לא עודכנו: {failed}")
    return not failed


def setup_menus(cfg, dry):
    msgs = {k: spell_numbers(v) for k, v in texts.menu_texts(cfg).items()}
    for k, v in msgs.items():
        validate_spoken(k or "ראשי", full_spelling(v))
    log("הודעות תפריט:")
    for k, t in msgs.items():
        log(f"  [{k or 'ראשי'}] {t}")
    if dry:
        return
    v = cfg.get("voice", {})
    tmp = tempfile.mkdtemp(prefix="wxm")
    items = [(k, t, os.path.join(tmp, f"m{i}")) for i, (k, t) in enumerate(msgs.items())]
    ok = make_voice(items, v)
    ym = Yemot(os.environ["YEMOT_NUMBER"], os.environ["YEMOT_PASSWORD"])
    ym.check_login()
    base = cfg["yemot"]["base"].rstrip("/")
    for k, t, _ in items:
        folder = base + ("/" + k if k else "/")
        folder = folder.rstrip("/") if k else folder
        target = (folder if folder.endswith("/") else folder + "/")
        if k in ok:
            ym.upload_audio(target + "M1000.wav", ok[k])
            ym.delete(target + "M1000.tts")
        else:
            ym.upload_text(target + "M1000.tts", azure_text(t))
        log("עלה תפריט:", target)


# ---------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--audio", action="store_true")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--setup", action="store_true")
    ap.add_argument("--live", action="store_true", help="רק העדכון השוטף של שלוחה 3")
    ap.add_argument("--now", help="לבדיקות: זמן מדומה, למשל 2026-12-11T06:40")
    args = ap.parse_args()

    with open(os.path.join(HERE, "config.json"), encoding="utf-8") as f:
        cfg = json.load(f)

    if args.setup:
        setup_menus(cfg, args.dry_run)
        return

    state = load_state()
    city_cfgs = texts.all_city_cfgs(cfg)
    reg_cfgs = cfg["regions"]

    # 1. תחזית בסיסית (חובה). בלעדיה אין עדכון - ונשאר העדכון הקודם בקו.
    city_fc = fetch_points(city_cfgs)
    reg_fc = fetch_points(reg_cfgs)
    now = datetime.fromisoformat(args.now) if args.now else israel_now(city_fc[0].get("utc_offset_seconds", 7200))
    cities = build_points(city_cfgs, city_fc)
    by_name = {c.name: c for c in cities}
    jlm = by_name.get("יְרוּשָׁלַיִם", cities[0])

    # 2. לוח שבתות וחגים (עם גיבוי מהמצב השמור אם Hebcal לא זמין)
    years = sorted({now.year, (now + timedelta(days=3)).year})
    try:
        yomtov = sorted(fetch_yomtov_dates(years))
        state["yomtov"] = sorted(set(state.get("yomtov", [])) | set(yomtov))[-80:]
    except Exception as e:  # noqa: BLE001
        warn("לא הצלחתי לבדוק חגים, משתמש ברשימה השמורה:", e)
        yomtov = state.get("yomtov", [])
    cal = HolyCalendar(jlm.sunset, yomtov, cfg["shabbat_guard"])
    try:
        state["special"] = fetch_special_days(sorted({now.year, (now + timedelta(days=8)).year}))
    except Exception as e:  # noqa: BLE001
        warn("לא הצלחתי לטעון ימים מיוחדים, משתמש ברשימה השמורה:", e)
    util.SPECIAL.update(state.get("special", {}))

    # 3. האם עכשיו זמן עדכון?
    regions_basic = build_points(reg_cfgs, reg_fc)
    alerts = texts.detect_alerts(regions_basic, now.date(), cfg["thresholds"])
    mode = cfg["boost"]["mode"]
    boost_active = mode == "on" or (mode == "auto" and bool(alerts))
    last = state.get("last_success")
    last_dt = datetime.fromisoformat(last) if last else None
    published = state.get("published", [])

    if cal.blocked(now):
        log(f"{now:%Y-%m-%d %H:%M} - שבת או חג. לא מפרסמים.")
        if not args.dry_run:
            return
    slot = due_slot(now, cfg, cal, published, boost_active, last_dt)
    if args.force or (args.dry_run and not args.live):
        slot = slot or (now.replace(second=0, microsecond=0), "manual")
    live_key = live_due(now, cfg, state, cal)
    if args.live:
        slot, live_key = None, now.strftime("%Y-%m-%dT%H")
    if not slot and not live_key:
        log(f"{now:%Y-%m-%d %H:%M} - אין עדכון שמחכה. יוצא.")
        return
    only_live = not slot
    if slot:
        slot_time, slot_kind = slot
        log(f"{now:%Y-%m-%d %H:%M} - מפרסם משבצת {slot_time:%Y-%m-%d %H:%M} ({slot_kind}), התראות: {len(alerts)}")
    else:
        slot_kind = "live"
        log(f"{now:%Y-%m-%d %H:%M} - עדכון שוטף שעתי (שלוחה {cfg['yemot']['live']}), התראות: {len(alerts)}")

    # 4. מודלים ואנסמבלים (לא חובה)
    models = fetch_models(reg_cfgs, list(cfg["models"]))
    ens = {"ecmwf_ifs025": fetch_ensemble(reg_cfgs, "ecmwf_ifs025"),
           "gfs025": fetch_ensemble(reg_cfgs, "gfs025")}
    regions = build_points(reg_cfgs, reg_fc, models, cfg["models"], ens)
    alerts = texts.detect_alerts(regions, now.date(), cfg["thresholds"])

    # 5. הפקה
    files, errors = produce(cfg, now, regions, cities, alerts, state, only_live=only_live)
    must = cfg["yemot"]["live"] if only_live else cfg["yemot"]["national"]
    if must not in files:
        sys.exit("ההפקה נכשלה - לא מפרסמים כלום, העדכון הקודם נשאר בקו. " + "; ".join(errors))

    os.makedirs(OUT, exist_ok=True)
    report = "last_live.txt" if only_live else "last_update.txt"
    with open(os.path.join(OUT, report), "w", encoding="utf-8") as f:
        f.write(f"עדכון {now:%Y-%m-%d %H:%M} (משבצת {slot_kind})\n\n")
        for path, text in files.items():
            f.write(f"===== {path} =====\n{text}\n\n")

    if args.dry_run:
        show = [cfg["yemot"]["national"], cfg["yemot"]["live"]] + [c["path"] for c in city_cfgs[:2]]
        for path in show:
            if path in files:
                log(f"\n===== {path} =====\n{files[path]}")
        log(f"\nסה\"כ {len(files)} קבצים. שגיאות הפקה: {errors or 'אין'}")
        if args.audio:
            d = os.path.join(OUT, "sample")
            os.makedirs(d, exist_ok=True)
            sample = {k: files[k] for k in show if k in files}
            publish(cfg, sample, state, dry_audio_dir=d)
            log("קבצי קול לדוגמה:", d)
        log("(dry-run: לא הועלה כלום)")
        return

    if cal.blocked(israel_now(city_fc[0].get("utc_offset_seconds", 7200))):
        log("נכנסה שבת/חג בזמן ההפקה - לא מפרסמים.")
        return

    # המהדורה היומית (edition.py) מחליפה את התחזית המלאה בשלוחה שלה - חוץ מיום שישי
    ec = cfg.get("edition", {})
    if ec.get("enabled") and not ec.get("separate_line") and heb_day(now.date()) != 5:
        files.pop(ec.get("path"), None)
    all_ok = publish(cfg, files, state, stamp=now)

    # 6. שמירת מצב
    p = next((r.cur.get("pressure_msl") for r in regions if "גּוּשׁ" in r.short and r.cur), None)
    if p:
        state["pressure"] = {"time": now.isoformat(timespec="minutes"), "value": p}
    if cfg["yemot"]["live"] in files and (all_ok or only_live):
        state["live_published"] = (state.get("live_published", []) + [now.strftime("%Y-%m-%dT%H")])[-48:]
    if not only_live:
        state["snapshot"] = {"time": now.isoformat(timespec="minutes"),
                             "rain": texts.models_snapshot(regions, cfg.get("model_focus_regions", []), now.date())}
        if all_ok:
            state["published"] = (published + [slot_time.isoformat(timespec="minutes")])[-60:]
            state["last_success"] = now.isoformat(timespec="minutes")
    state["last_attempt"] = now.isoformat(timespec="minutes")
    save_state(state)
    if not all_ok or errors:
        sys.exit("העדכון עלה חלקית. ננסה שוב בהרצה הבאה. " + "; ".join(errors))
    log("הכל עלה בהצלחה.")


def live_due(now, cfg, state, cal):
    """עדכון שוטף שעתי לשלוחה 3: פעם בשעה, בשעות הפעילות, לא בשבת ובחג."""
    lv = cfg.get("live", {})
    if not lv.get("enabled") or not cfg["yemot"].get("live") or cal.blocked(now):
        return None
    hm = now.strftime("%H:%M")
    if not (lv.get("from", "06:00") <= hm <= lv.get("to", "23:30")):
        return None
    key = now.strftime("%Y-%m-%dT%H")
    if key in state.get("live_published", []):
        return None
    return key


if __name__ == "__main__":
    main()
