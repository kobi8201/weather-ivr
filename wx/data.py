# -*- coding: utf-8 -*-
"""משיכת נתונים מ-Open-Meteo ו-Hebcal, ומבנה נתונים לנקודה (עיר או אזור)."""
import statistics
from datetime import date, datetime, timedelta

from .util import http_get_json, safe_list_get, warn

FORECAST = "https://api.open-meteo.com/v1/forecast"
ENSEMBLE = "https://ensemble-api.open-meteo.com/v1/ensemble"

DAILY = ("weather_code,temperature_2m_max,temperature_2m_min,apparent_temperature_min,apparent_temperature_max,"
         "precipitation_sum,precipitation_probability_max,wind_gusts_10m_max,uv_index_max,snowfall_sum,sunset")
HOURLY = ("temperature_2m,apparent_temperature,precipitation,precipitation_probability,"
          "wind_gusts_10m,weather_code,cape,freezing_level_height,relative_humidity_2m")
CURRENT = ("temperature_2m,apparent_temperature,relative_humidity_2m,precipitation,weather_code,"
           "wind_speed_10m,wind_gusts_10m,pressure_msl")


def _as_list(x):
    return x if isinstance(x, list) else [x]


def _coords(points):
    return {
        "latitude": ",".join(str(p["latitude"]) for p in points),
        "longitude": ",".join(str(p["longitude"]) for p in points),
        "timezone": "Asia/Jerusalem",
    }


def fetch_points(points, days=9):
    """תחזית מלאה (שעתית + יומית) לרשימת נקודות, בקריאה אחת."""
    data = _as_list(http_get_json(FORECAST, {**_coords(points), "forecast_days": days,
                                            "daily": DAILY, "hourly": HOURLY,
                                            "current": CURRENT}))
    if len(data) != len(points):
        raise RuntimeError(f"התקבלו {len(data)} תחזיות במקום {len(points)}")
    return data


def fetch_models(points, models):
    try:
        data = _as_list(http_get_json(FORECAST, {
            **_coords(points), "forecast_days": 8, "models": ",".join(models),
            "daily": "temperature_2m_max,temperature_2m_min,precipitation_sum,wind_gusts_10m_max,snowfall_sum",
        }))
        return data if len(data) == len(points) else None
    except Exception as e:  # noqa: BLE001 - המודלים הם תוספת, לא חובה
        warn("כשל במשיכת מודלים:", e)
        return None


def fetch_ensemble(points, model):
    """לכל נקודה: רשימת ימים עם אחוז התרחישים שמביאים גשם / יותר מ-10 / יותר מ-20 מ"מ / שלג."""
    try:
        data = _as_list(http_get_json(ENSEMBLE, {
            **_coords(points), "forecast_days": 8, "daily": "precipitation_sum,snowfall_sum", "models": model,
        }))
    except Exception as e:  # noqa: BLE001
        warn("כשל באנסמבל", model, e)
        return None
    if len(data) != len(points):
        return None
    result = []
    for loc in data:
        daily = loc.get("daily", {})
        times = daily.get("time", [])
        rain_m = [v for k, v in daily.items() if k.startswith("precipitation_sum")]
        snow_m = [v for k, v in daily.items() if k.startswith("snowfall_sum")]
        days = {}
        for i, t in enumerate(times):
            vals = [m[i] for m in rain_m if i < len(m) and m[i] is not None]
            snows = [m[i] for m in snow_m if i < len(m) and m[i] is not None]
            if not vals:
                continue
            n = len(vals)
            days[t] = {
                "n": n,
                "p_rain": 100.0 * sum(v >= 1 for v in vals) / n,
                "p10": 100.0 * sum(v >= 10 for v in vals) / n,
                "p20": 100.0 * sum(v >= 20 for v in vals) / n,
                "p_snow": (100.0 * sum(v >= 1 for v in snows) / len(snows)) if snows else 0.0,
            }
        result.append(days)
    return result


def fetch_yomtov_dates(years):
    dates = set()
    for y in years:
        data = http_get_json("https://www.hebcal.com/hebcal", {
            "v": 1, "cfg": "json", "maj": "on", "i": "on", "year": y,
            "c": "off", "s": "off", "mod": "off", "nx": "off", "ss": "off", "mf": "off",
        }, tries=3)
        for it in data.get("items", []):
            if it.get("yomtov"):
                dates.add(it["date"][:10])
    return dates


# ---------------------------------------------------------------- נקודה
class Point:
    """עיר או אזור, עם נתונים שעתיים ויומיים, ואופציונלית מודלים ואנסמבלים."""

    def __init__(self, cfg, fc, models=None, model_names=None, ens=None):
        self.cfg = cfg
        self.name = cfg["name"]
        self.short = cfg.get("short", cfg["name"])
        self.d = fc["daily"]
        self.h = fc["hourly"]
        self.dates = [date.fromisoformat(t) for t in self.d["time"]]
        self.htimes = [datetime.fromisoformat(t) for t in self.h["time"]]
        self.md = models["daily"] if models else None
        self.model_names = model_names or {}
        self.ens = ens or {}
        self.offset = fc.get("utc_offset_seconds", 7200)
        self.cur = fc.get("current") or {}

    # --- יומי
    def idx(self, d):
        try:
            return self.dates.index(d)
        except ValueError:
            return None

    def day(self, d, var, default=0.0):
        i = self.idx(d)
        if i is None:
            return default
        v = safe_list_get(self.d.get(var), i)
        return default if v is None else v

    def sunset(self, d):
        i = self.idx(d)
        if i is None or not self.d.get("sunset"):
            return datetime.combine(d, datetime.min.time()).replace(hour=16, minute=45)
        return datetime.fromisoformat(self.d["sunset"][i])

    # --- מודלים
    def model_vals(self, var, d):
        if not self.md:
            return []
        t = d.isoformat()
        if t not in self.md.get("time", []):
            return []
        j = self.md["time"].index(t)
        out = []
        for key, heb in self.model_names.items():
            v = safe_list_get(self.md.get(f"{var}_{key}"), j)
            if v is not None:
                out.append((heb, v))
        return out

    def model_median(self, var, d):
        vals = [v for _, v in self.model_vals(var, d)]
        return statistics.median(vals) if vals else None

    def ens_day(self, model, d):
        e = self.ens.get(model)
        return e.get(d.isoformat()) if e else None

    # --- שעתי
    def window(self, start, end):
        """סטטיסטיקה לחלון זמן [start, end)."""
        idx = [i for i, t in enumerate(self.htimes) if start <= t < end]
        if not idx:
            return None
        h = self.h

        def col(var, default=0.0):
            return [default if h[var][i] is None else h[var][i] for i in idx]

        temps = col("temperature_2m")
        feels = col("apparent_temperature")
        codes = [int(c) for c in col("weather_code", 0)]
        return {
            "start": start, "end": end,
            "tmin": min(temps), "tmax": max(temps),
            "feel_min": min(feels), "feel_max": max(feels),
            "rain": sum(col("precipitation")),
            "prob": max(col("precipitation_probability")),
            "gust": max(col("wind_gusts_10m")),
            "code": max(set(codes), key=codes.count),
            "storm": sum(c >= 95 for c in codes) >= 1,
            "snow": any(c in (71, 73, 75, 77, 85, 86) for c in codes),
            "cape": max(col("cape")) if "cape" in h else 0.0,
            "freeze": min(col("freezing_level_height", 9999.0)) if "freezing_level_height" in h else 9999.0,
            "hours": len(idx),
        }


def build_points(cfgs, fcs, models=None, model_names=None, ens_by_model=None):
    pts = []
    for k, c in enumerate(cfgs):
        ens = {}
        for m, lst in (ens_by_model or {}).items():
            if lst:
                ens[m] = lst[k]
        md = models[k] if models else None
        pts.append(Point(c, fcs[k], md, model_names, ens))
    return pts


def at(d, hour, minute=0):
    return datetime.combine(d, datetime.min.time()) + timedelta(hours=hour, minutes=minute)
