from shutil import copytree

from .core import (
    DAY,
    UTC,
    catalog,
    datetime,
    encode,
    instant,
    parse,
    require,
    rows,
    stamp,
)
from .demo import END, tiny
from .predict import public


def save(file, obj):
    file.parent.mkdir(exist_ok=True, parents=True)
    file.write_text(encode(obj))


def build(root, out, demo=False, now=None):
    cat = tiny if (root / "catalog/tiny.json").exists() else catalog
    source = root / "catalog" / (cat["version"] + ".json")
    require(
        not source.is_symlink()
        and not source.parent.is_symlink()
        and source.stat().st_size < 65536
        and parse(source.read_text()) == cat,
        "catalog mismatch",
    )
    now = now or (END if demo or cat == tiny else datetime.now(UTC))
    days = [str((now - i * DAY).date()) for i in range(8)]
    areas = {
        a["id"]: dict(a, current=None, forecast_fetched_at=None, customers=None)
        for a in cat["areas"]
    }
    history = {
        (day, k): {"v": 1, "area": k, "day": day, "counts": {}, "weather": {}}
        for day in days
        for k in areas
    }
    current = {
        "v": 1,
        "catalog": cat["version"],
        "areas": list(areas.values()),
        "demo_at": stamp(now) if demo or cat == tiny else None,
        "generated_at": None,
        "customers": None,
        "outages": None,
    }
    forecasts = {}
    for kind, r, _ in rows(root, cat):
        if kind == "forecast":
            if "wind" in r:
                areas[r["area"]]["wind"] = [
                    round(x) if x is not None else None for x in r.pop("wind")
                ]
            forecasts[r["area"]] = r
            areas[r["area"]]["forecast_fetched_at"] = r["fetched_at"]
            continue
        time = r["generated_at" if kind == "outages" else "valid_at"]
        day = time[:10]
        sec = int(instant(time).timestamp()) % 86400
        if kind == "outages":
            for key in ("generated_at", "customers", "outages"):
                current[key] = r[key]
            for k, x in r["areas"].items():
                areas[k]["customers"] = x
                if day in days:
                    history[day, k]["counts"][sec] = [x, r["customers"], r["outages"]]
        else:
            k = r["area"]
            areas[k]["current"] = r
            if day in days:
                history[day, k]["weather"][sec] = [r["temp_c"], r["gust_kmh"]]
    require(not out.exists(), "choose a new output directory")
    copytree("site", out)
    base = out / "data/v1"
    save(base / "current.json", current)
    if not current["demo_at"]:
        save(base / "outlook.json", public(root / "county", now, forecasts))
    for k, r in forecasts.items():
        save(base / "forecast" / f"{k}.json", r)
    for (day, k), obj in history.items():
        for field in ("counts", "weather"):
            obj[field] = [[s, *v] for s, v in sorted(obj[field].items())]
        save(base / "history" / day / f"{k}.json", obj)
