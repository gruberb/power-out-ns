"""One GFS previous_day1 estimate per county and six-hour UTC window."""

import math
import sys
import time
from pathlib import Path
from urllib.parse import urlencode

from .core import HOUR, encode, instant, number, parse, require, stamp
from .live import clock, fetch
from .shadow import direction, score

MODEL = parse(Path("config/gfs.json").read_text())
COMMUNITIES = parse(Path("config/community-counties.json").read_text())
ORIGIN = "https://previous-runs-api.open-meteo.com/v1/forecast?"
VARS = [
    v + "_previous_day1"
    for v in ("wind_gusts_10m", "temperature_2m", "precipitation", "wind_direction_10m")
]
BLOCK = 6 * HOUR


def features(point, obj, start):
    x, y = number(obj["longitude"]), number(obj["latitude"])
    require(
        math.hypot((x - point["longitude"]) * 78, (y - point["latitude"]) * 111) < 30
        and number(obj["utc_offset_seconds"]) == 0,
        "unexpected GFS grid",
    )
    h = obj["hourly"]
    times = h["time"]
    keys = [(start + i * HOUR).strftime("%Y-%m-%dT%H:%M") for i in range(1, 7)]
    pos = times.index(keys[0])
    require(
        times[pos : pos + 6] == keys and len(set(times)) == len(times),
        "incomplete GFS window",
    )
    values = []
    for k, u in zip(VARS, ["km/h", "°C", "mm", "°"]):
        require(
            obj["hourly_units"][k] == u and len(h[k]) == len(times),
            "wrong GFS units or length",
        )
        values.append([number(n) for n in h[k][pos : pos + 6]])
    gust, temp, precip, deg = values
    require(
        min(gust + precip) >= 0 and all(0 <= d <= 360 for d in deg),
        "invalid GFS weather",
    )
    north, east = direction(deg)
    return {
        "county": point["county"],
        "start_utc": stamp(start),
        "peak_gust_kmh": max(gust),
        "temperature_c": sum(temp) / 6,
        "precipitation_mm": sum(precip),
        "north": north,
        "east": east,
        "grid": [x, y],
        "hours": values,
    }


def estimate(row):
    p = score(MODEL, row, "direction")
    require(p is not None, "incomplete county inputs")
    return round(p, 7)


def initial():
    # Saved GFS aggregates from the study, valid only for this dated window.
    rows = parse(Path("config/2026-12-26T06.json").read_text())
    return {
        "start": "2026-12-26T06:00:00Z",
        "model": MODEL["model_id"],
        "counties": {r["county"]: estimate(r) for r in rows},
        "study": True,
    }


def collect(root, now=clock):
    t = now()
    decision = t.replace(hour=t.hour // 6 * 6, minute=0, second=0, microsecond=0)
    start = decision + 2 * BLOCK
    if stamp(start) == initial()["start"]:
        return
    root.mkdir(parents=True, exist_ok=True)
    file = root / start.strftime("%Y%m%d%H.json")
    log = (
        parse(file.read_text())
        if file.exists()
        else {
            "start": stamp(start),
            "decision": stamp(decision),
            "model": MODEL["model_id"],
            "counties": {},
            "records": {},
        }
    )
    deadline = time.monotonic() + 55
    for point in MODEL["counties"]:
        county = point["county"]
        if county in log["counties"]:
            continue
        query = {
            "latitude": point["latitude"],
            "longitude": point["longitude"],
            "models": "gfs_global",
            "timezone": "GMT",
            "start_date": str(start.date()),
            "end_date": str((start + BLOCK).date()),
            "hourly": ",".join(VARS),
        }
        obj = fetch(ORIGIN + urlencode(query), deadline)
        received = now()
        if received >= decision + BLOCK:
            break
        try:
            row = features(point, obj, start)
            log["counties"][county] = estimate(row)
            log["records"][county] = {"received": stamp(received), "inputs": row}
        except (TypeError, ValueError, KeyError) as e:
            print(county, e, file=sys.stderr)
            continue
        file.with_suffix(".tmp").write_text(encode(log))
        file.with_suffix(".tmp").replace(file)
    require(len(log["counties"]) == 18, "incomplete GFS coverage")


def public(root, t, forecasts):
    windows = []
    sources = [initial()]
    require(not root.is_symlink(), "unsafe prediction directory")
    for file in sorted(root.glob("*.json")):
        if file.stem < (t - BLOCK).strftime("%Y%m%d%H"):
            continue
        require(
            not file.is_symlink() and file.stat().st_size < 100000, "invalid county log"
        )
        sources.append(parse(file.read_text()))
    for log in sources:
        start = instant(log["start"])
        if not start <= t + 2 * BLOCK or start + BLOCK <= t:
            continue
        probs = log["counties"]
        require(
            log["model"] == MODEL["model_id"]
            and all(
                c in COMMUNITIES.values() and 0 <= number(v) <= 1
                for c, v in probs.items()
            ),
            "invalid estimates",
        )
        window = {
            "start": stamp(start),
            "probabilities": probs,
            "weather": {},
            "received": {c: r["received"] for c, r in log.get("records", {}).items()},
        }
        for area, r in forecasts.items():
            i = (start + HOUR - instant(r["start"])) // HOUR
            if not 0 <= i <= 66:
                continue
            gust = r["gust_kmh"][i : i + 6]
            snow = r["snow_cm"][i : i + 6]
            window["weather"][area] = [
                None if None in gust else max(gust),
                None if None in snow else round(sum(snow), 2),
                r["fetched_at"],
            ]
        windows.append(window)
    return {
        "v": 1,
        "model": MODEL["model_id"],
        "threshold": 100,
        "communities": COMMUNITIES,
        "windows": windows,
    }


if __name__ == "__main__":
    collect(Path(sys.argv[1]))
