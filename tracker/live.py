import gzip
import io
import math
import sys
import time
from datetime import datetime
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, build_opener

from .core import HOUR, UTC, directory, fields, number, pair, parse, require, stamp

BASE = "https://outagemap.nspower.ca/resources/data/external/interval_generation_data/"
WEATHER = "https://api.open-meteo.com/v1/forecast?"
variables = ["temperature_2m", "wind_gusts_10m", "snowfall", "rain"]
units = ["°C", "km/h", "cm", "mm"]


def clock():
    return datetime.now(UTC)


class Direct(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def read(stream, cap):
    raw = stream.read(cap + 1)
    require(len(raw) <= cap, "response too large")
    if raw.startswith(b"\x1f\x8b"):
        raw = gzip.GzipFile(fileobj=io.BytesIO(raw)).read(cap + 1)
        require(len(raw) <= cap, "gzip too large")
    return parse(raw.decode())


def fetch(url, deadline, cap=2 * 1024**2, timeout=8, retries=2):
    for attempt in range(retries + 1):
        try:
            remaining = deadline - time.monotonic()
            require(remaining > 0, "collection deadline reached")
            with build_opener(Direct).open(
                url, timeout=min(timeout, remaining)
            ) as response:
                return read(response, cap)
        except OSError as e:
            if attempt == retries:
                raise
            delay = 2**attempt
            if isinstance(e, HTTPError):
                if e.code < 500 and e.code != 429:
                    raise
                delay = max(delay, int(e.headers.get("Retry-After", 0)))
            require(time.monotonic() + delay < deadline, "defer retry")
            time.sleep(delay)


def weather(a, obj, t, kind, km=25):
    lon, lat = a["point"]
    x, y = number(obj["longitude"]), number(obj["latitude"])
    require(
        math.hypot((x - lon) * 111 * math.cos(math.radians(lat)), (y - lat) * 111) <= km
        and number(obj["utc_offset_seconds"]) == 0,
        "wrong grid or UTC offset",
    )
    result = {"area": a["id"], "grid": [x, y]}
    part = "current" if kind == "current" else "hourly"
    data = obj[part]
    for v, u in zip(variables, units):
        if kind == "current" and v == "snowfall":
            break
        require(obj[part + "_units"][v] == u, "wrong unit " + v)

    def utc(s):
        return datetime.strptime(s, "%Y-%m-%dT%H:%M").replace(tzinfo=UTC)

    if kind == "current":
        return dict(
            result,
            valid_at=stamp(utc(data["time"])),
            interval_s=data["interval"],
            temp_c=data[variables[0]],
            gust_kmh=data[variables[1]],
        )
    times = [utc(s) for s in data["time"]]
    length = len(times)
    require(length in (73, 193), "invalid forecast length")
    start = t.replace(minute=0, second=0, microsecond=0) + HOUR
    require(
        times == [start + i * HOUR for i in range(-1, length - 1)],
        "incomplete forecast window",
    )
    for k, v in zip(fields, variables):
        require(len(data[v]) == length, "unaligned " + v)
        result[k] = data[v][1:73]
    if length == 193:
        result["wind"] = data[variables[1]][1:]
    return dict(result, start=stamp(start), model="best_match", issued_at=None)


def collect(j, now=clock, budget=90):
    deadline = time.monotonic() + budget
    errors = []
    try:
        d = directory(fetch(BASE + "metadata.json", deadline)["directory"])
        if ("outages", d) not in j.seen:
            s, r = [
                fetch(BASE + d + "/" + f + ".json", deadline)
                for f in ("data", "report_servicearea")
            ]
            j.add("outages", now(), pair(j.cat, d, s, r))
    except (OSError, ValueError, KeyError, TypeError) as e:
        errors.append(f"outages: {e}")
    # One coordinate per query avoids ambiguous matches around Halifax Harbour.
    for a in j.cat["areas"]:
        lon, lat = a["point"]
        q = {"latitude": lat, "longitude": lon, "timezone": "GMT"}
        due = []
        for k, h in [("current", 1), ("forecast", 6)]:
            if (k, (a["id"], int(now().timestamp()) // (3600 * h))) not in j.seen:
                due.append(k)
                if k == "current":
                    q.update(current=",".join(variables[:2]))
                else:
                    q.update(hourly=",".join(variables), forecast_hours=193)
        if not due:
            continue
        try:
            obj = fetch(WEATHER + urlencode(q), deadline)
            t = now()
        except (OSError, ValueError) as e:
            errors.append(f"{a['id']}: {e}")
            continue
        for k in due:
            try:
                j.add(k, t, weather(a, obj, t, k))
            except (ValueError, KeyError, TypeError, IndexError) as e:
                errors.append(f"{a['id']} {k}: {e}")
    if errors:
        sys.exit("\n".join(errors))
