"""Offline county evaluation using GFS Global previous_day1 aggregates only."""

import math
from datetime import datetime

from .core import HOUR, encode, number, require, stamp


def direction(degrees):
    angles = [math.radians(number(x)) for x in degrees]
    return tuple(
        sum(fn(x) for x in angles) / len(angles) for fn in (math.cos, math.sin)
    )


def score(model, row, variant=None):
    try:
        t = datetime.fromisoformat(row["start_utc"].replace("Z", "+00:00"))
        require(
            t.utcoffset() == 0 * HOUR
            and t.hour % 6 == t.minute == t.second == t.microsecond == 0,
            "invalid window",
        )

        def value(key):
            x = row[key]
            return number(float(x) if isinstance(x, str) else x)

        g = value("peak_gust_kmh" if variant else "max_gust_kmh")
        temp = value("temperature_c" if variant else "mean_temperature_c")
        rain = value("precipitation_mm")
        require(min(g, rain) >= 0, "negative input")
        angle = math.tau * (t.timetuple().tm_yday - 1) / 365.25
        wind = (min(110, max(40, g)) - 40) / 10
        wet = math.log1p(min(30, rain))
        features = {
            "annual_sin": math.sin(angle),
            "annual_cos": math.cos(angle),
            "wind": wind,
            "wet": wet,
            "cold_wet": wet if temp <= 2 else 0,
        }
        if variant:
            m = model["models"][variant]
            county = m["county"][row["county"]]
            terms = m["terms"]
            if variant != "original":
                for key in ("north", "east"):
                    features[key] = value(key)
                    features[key + "_wind"] = features[key] * wind / 2
            if variant == "combined":
                features["soil"] = (value("soil_10_40") - 0.30) / 0.10
                features["rain"] = (
                    math.log1p(value("rain_72h_mm")) - model["log_rain_center"]
                )
        else:
            m = model
            county = {a["county"]: a["coefficient"] for a in m["counties"]}[
                row["county"]
            ]
            terms = {
                "annual_sin": m["annual_sin"],
                "annual_cos": m["annual_cos"],
                "wind": m["wind"],
                "wet": m["precipitation"],
                "cold_wet": m["cold_precipitation"],
            }
        z = (
            m["intercept"]
            + county
            + m["utc_start_hour"][t.strftime("%H")]
            + sum(w * features[k] for k, w in terms.items())
        )
        return 1 / (1 + math.exp(-z))
    except (KeyError, ValueError, TypeError, OverflowError):
        return None


def record(root, model, row, received):
    start = datetime.fromisoformat(row["start_utc"].replace("Z", "+00:00"))
    decision = start - 12 * HOUR
    require(received <= decision, "input arrived after decision")
    threshold = model.get("threshold_customers", 500)
    variants = (
        ["original", "direction", "gust_direction", "combined"]
        if threshold == 100
        else [None]
    )
    result = {
        "model": model["model_id"],
        "threshold": threshold,
        "decision": stamp(decision),
        "received": stamp(received),
        "inputs": row,
        "probabilities": {v or "original": score(model, row, v) for v in variants},
    }
    import hashlib

    key = hashlib.sha256(
        encode([model["model_id"], row["county"], stamp(start)]).encode()
    ).hexdigest()
    root.mkdir(exist_ok=True, parents=True)
    with (root / (key + ".json")).open("x") as f:
        f.write(encode(result))
