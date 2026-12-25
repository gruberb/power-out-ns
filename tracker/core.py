import json
import math
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

HOUR = timedelta(hours=1)
DAY = 24 * HOUR
UTC = timezone.utc
fields = ["temp_c", "gust_kmh", "snow_cm", "rain_mm"]


def require(condition, message):
    if not condition:
        raise ValueError(message)


def unique(pairs):
    d = dict(pairs)
    require(len(d) == len(pairs), "duplicate JSON key")
    return d


def number(x):
    require(type(x) in (int, float) and math.isfinite(x), "expected finite number")
    return x


def parse(raw):
    return json.loads(
        raw,
        object_pairs_hook=unique,
        parse_constant=number,
        parse_float=lambda x: number(float(x)),
    )


def encode(x):
    return json.dumps(x, sort_keys=True, allow_nan=False, separators=(",", ":")) + "\n"


def stamp(t):
    return t.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def instant(s):
    return datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)


def directory(d):
    require(re.fullmatch("[0-9]{4}(_[0-9]{2}){5}", d), "invalid directory")
    datetime.strptime(d, "%Y_%m_%d_%H_%M_%S")
    return d


def count(x):
    if isinstance(x, dict):
        require(type(x.get("masked", False)) is bool, "invalid mask")
        if x.get("masked"):
            return "masked"
        x = x["val"]
    require(x is None or type(x) is int and 0 <= x <= 2000000, "invalid count")
    return x


def pair(catalog, d, summary, report):
    s = summary["summaryFileData"]
    for flag in [
        s.get("overwritten_ca", False),
        s.get("overwritten_etr", False),
        s.get("page_mode", {}).get("pausePublish", False),
    ]:
        require(flag is False, "publication paused or overridden")
    t = datetime.strptime(s["date_generated"], "%Y-%m-%dT%H:%M:%S%z")
    (root,) = [a for a in report["file_data"]["areas"] if a["area_name"] == "NSP"]
    total = count(s["total_cust_a"])
    check = count(root["cust_a"])
    if type(total) == type(check) == int:
        require(total == check, "NSP total mismatch")
    labels = {a["label"].casefold(): a["id"] for a in catalog["areas"]}
    areas = {}
    for a in root["areas"]:
        key = a["area_name"].strip().casefold()
        require(
            key in labels and labels[key] not in areas,
            "unknown or duplicate area " + key,
        )
        areas[labels[key]] = count(a["cust_a"])
    require(len(areas) == len(labels), "incomplete roster")
    return {
        "directory": directory(d),
        "generated_at": stamp(t),
        "customers": total,
        "outages": count(s["total_outages"]),
        "areas": areas,
    }


catalog = parse(Path("config/areas.json").read_text())


def validate(kind, r, cat):
    require(r["v"] == 1 and r["catalog"] == cat["version"], "unknown schema or catalog")
    ids = {a["id"] for a in cat["areas"]}
    when = instant(r["fetched_at"])
    if kind == "outages":
        require(r["areas"].keys() == ids, "wrong roster")
        instant(r["generated_at"])
        for x in [r["customers"], r["outages"], *r["areas"].values()]:
            if x != "masked":
                require(count(x) == x, "invalid normalized count")
        return directory(r["directory"])
    require(r["area"] in ids, "unknown area")
    lon, lat = r["grid"]
    require(abs(number(lon)) <= 180 and abs(number(lat)) <= 90, "bad coordinates")
    forecast = kind == "forecast"
    if forecast:
        require(
            instant(r["start"]) == when.replace(minute=0, second=0) + HOUR
            and r["model"] == "best_match"
            and r["issued_at"] is None,
            "invalid forecast metadata",
        )
    else:
        instant(r["valid_at"])
        require(type(r["interval_s"]) is int and r["interval_s"] > 0, "bad interval")
    if forecast and "wind" in r:
        wind = r["wind"]
        require(
            isinstance(wind, list)
            and len(wind) == 192
            and wind[:72] == r["gust_kmh"]
            and all(x is None or 0 <= number(x) <= 500 for x in wind),
            "invalid weekly gusts",
        )
    usable = False
    for k in fields if forecast else fields[:2]:
        seq = r[k] if forecast else [r[k]]
        require(
            type(seq) == list and len(seq) == (72 if forecast else 1),
            "wrong series length",
        )
        for x in seq:
            if x is not None:
                require(number(x) >= (-100 if k == "temp_c" else 0), "invalid " + k)
                usable = True
    require(usable, "empty weather")
    return r["area"], int(when.timestamp()) // (21600 if forecast else 3600)


def rows(root, cat=catalog):
    for path in sorted(root.glob("days/*/*")):
        try:
            require(
                not any(p.is_symlink() for p in [root / "days", path.parent, path])
                and path.is_file()
                and path.stat().st_size <= 8 * 1024**2
                and path.name in ("current.jsonl", "forecast.jsonl", "outages.jsonl"),
                "unsafe journal file",
            )
            with path.open() as f:
                for i, line in enumerate(f, 1):
                    r = parse(line)
                    require(
                        line.endswith("\n")
                        and r["fetched_at"][:10] == path.parent.name,
                        "wrong partition or incomplete line",
                    )
                    yield path.stem, r, validate(path.stem, r, cat)
        except Exception as e:
            raise ValueError(f"{path}:{locals().get('i', 0)}: {e}") from e


class Journal:
    def __init__(self, root, cat=catalog):
        self.root = root
        self.cat = cat
        self.seen = {}
        self.latest = None
        file = root / "catalog" / (cat["version"] + ".json")
        require(
            not file.is_symlink() and not file.parent.is_symlink(), "unsafe catalog"
        )
        if file.exists():
            require(parse(file.read_text()) == cat, "catalog conflict")
        else:
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(encode(cat))
        for k, r, key in rows(root, cat):
            self.accept(k, r, key)

    def accept(self, k, r, key):
        previous = self.seen.get((k, key))
        if previous:
            if k == "outages":
                require(
                    dict(previous, fetched_at=r["fetched_at"]) == r,
                    "directory conflict",
                )
            return False
        if k == "outages":
            if self.latest:
                require(
                    r["generated_at"] >= self.latest["generated_at"], "stale generation"
                )
                if r["generated_at"] == self.latest["generated_at"]:
                    require(
                        all(
                            r[x] == self.latest[x]
                            for x in ["customers", "outages", "areas"]
                        ),
                        "generation conflict",
                    )
            self.latest = r
        self.seen[k, key] = r
        return True

    def add(self, k, t, data):
        r = dict(data, v=1, catalog=self.cat["version"], fetched_at=stamp(t))
        key = validate(k, r, self.cat)
        if not self.accept(k, r, key):
            return
        day = self.root / "days" / str(t.date())
        require(not day.is_symlink(), "unsafe day")
        day.mkdir(parents=True, exist_ok=True)
        with (day / (k + ".jsonl")).open("a") as f:
            f.write(encode(r))
