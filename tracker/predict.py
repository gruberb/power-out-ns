"""Score upcoming six-hour UTC windows with the frozen GFS direction model."""

import math
import sys
import time
from pathlib import Path
from urllib.parse import urlencode

from .core import HOUR, encode, instant, number, parse, require, stamp
from .live import WEATHER, clock, fetch
from .shadow import direction, score

MODEL = parse(Path("config/gfs.json").read_text())
COMMUNITIES = parse(Path("config/community-counties.json").read_text())
VARS = [
    "wind_gusts_10m",
    "temperature_2m",
    "precipitation",
    "wind_direction_10m",
    "snowfall",
]
BLOCK = 6 * HOUR
WINDOWS = 28


def slot(t):
    return t.replace(hour=t.hour // 6 * 6, minute=0, second=0, microsecond=0)


def series(point, obj, received):
    x, y = number(obj["longitude"]), number(obj["latitude"])
    require(
        math.hypot((x - point["longitude"]) * 78, (y - point["latitude"]) * 111) < 30
        and number(obj["utc_offset_seconds"]) == 0,
        "unexpected GFS grid",
    )
    h = obj["hourly"]
    times = h["time"]
    require(
        len(times) == len(set(times)) and times == sorted(times), "invalid GFS hours"
    )
    for k, u in zip(VARS, ["km/h", "°C", "mm", "°", "cm"]):
        require(
            obj["hourly_units"][k] == u and len(h[k]) == len(times),
            "wrong GFS units or length",
        )
    first = slot(received) + BLOCK
    # Preceding-hour observations at 01 through 06 describe the 00–06 block.
    keys = [
        (first + i * HOUR).strftime("%Y-%m-%dT%H:%M") for i in range(1, WINDOWS * 6 + 1)
    ]
    pos = times.index(keys[0])
    require(times[pos : pos + len(keys)] == keys, "incomplete GFS timeline")
    records = []
    for i in range(WINDOWS):
        start = first + i * BLOCK
        idx = pos + i * 6
        values = [h[k][idx : idx + 6] for k in VARS]
        gust, temp, precip, deg, snow = values
        if any(None in a for a in values[:4]):
            records.append(None)
            continue
        require(
            all(0 <= number(v) <= 500 for v in gust)
            and all(-100 <= number(v) <= 70 for v in temp)
            and all(number(v) >= 0 for v in precip)
            and all(0 <= number(v) <= 360 for v in deg),
            "invalid GFS inputs",
        )
        north, east = direction(deg)
        row = {
            "county": point["county"],
            "start_utc": stamp(start),
            "peak_gust_kmh": max(gust),
            "temperature_c": sum(temp) / 6,
            "precipitation_mm": sum(precip),
            "north": north,
            "east": east,
        }
        p = score(MODEL, row, "direction")
        require(p is not None, "invalid county estimate")
        require(all(v is None or number(v) >= 0 for v in snow), "invalid snowfall")
        records.append(
            [round(p, 7), max(gust), None if None in snow else round(sum(snow), 2)]
        )
    require(any(records), "no complete GFS windows")
    return {
        "fetched_at": stamp(received),
        "start": stamp(first),
        "grid": [x, y],
        "windows": records,
        "inputs": [h[k][pos : pos + len(keys)] for k in VARS],
    }


def collect(root, now=clock):
    decision = slot(now())
    require(not root.is_symlink(), "unsafe county directory")
    root.mkdir(parents=True, exist_ok=True)
    file = root / decision.strftime("gfs-%Y%m%d%H.json")
    log = (
        parse(file.read_text())
        if file.exists()
        else {"model": MODEL["model_id"], "counties": {}}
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
            "forecast_hours": 192,
            "hourly": ",".join(VARS),
        }
        try:
            obj = fetch(WEATHER + urlencode(query), deadline)
            received = now()
            if slot(received) != decision:
                break
            log["counties"][county] = series(point, obj, received)
        except (TypeError, ValueError, KeyError, OSError) as e:
            print(county, e, file=sys.stderr)
            if time.monotonic() >= deadline or "defer retry" in str(e):
                break
            continue
        file.with_suffix(".tmp").write_text(encode(log))
        file.with_suffix(".tmp").replace(file)
    require(len(log["counties"]) == 18, "incomplete GFS coverage")


def public(root, t):
    require(not root.is_symlink(), "unsafe prediction directory")
    counties = {}
    for file in sorted(root.glob("gfs-*.json"), reverse=True):
        if file.name < (t - 28 * BLOCK).strftime("gfs-%Y%m%d%H.json"):
            break
        require(
            not file.is_symlink() and file.stat().st_size < 300000, "invalid county log"
        )
        log = parse(file.read_text())
        require(log["model"] == MODEL["model_id"], "wrong model")
        for county, r in log["counties"].items():
            if county in counties or instant(r["fetched_at"]) > t:
                continue
            require(
                county in COMMUNITIES.values()
                and instant(r["start"]) == slot(instant(r["fetched_at"])) + BLOCK
                and len(r["windows"]) == WINDOWS,
                "invalid county series",
            )
            for v in r["windows"]:
                if v is not None:
                    p, gust, snow = v
                    require(
                        0 <= number(p) <= 1
                        and number(gust) >= 0
                        and (snow is None or number(snow) >= 0),
                        "invalid outlook values",
                    )
            counties[county] = {k: r[k] for k in ("fetched_at", "start", "windows")}
        if len(counties) == 18:
            break
    return {
        "v": 1,
        "model": MODEL["model_id"],
        "threshold": 100,
        "communities": COMMUNITIES,
        "counties": counties,
    }


if __name__ == "__main__":
    collect(Path(sys.argv[1]))
