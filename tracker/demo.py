import math

from .core import HOUR, Journal, catalog, fields, instant, pair, parse, stamp

END = instant("2026-01-15T18:00:00Z")
tiny = dict(
    catalog,
    version="tiny",
    areas=[a for a in catalog["areas"] if a["id"] in ("halifax", "sydney")],
)


def fixtures(path, root):
    j = Journal(root, tiny)
    for minute, *values in parse((path / "polls.json").read_text()):
        t = END + minute * HOUR / 60
        children = [
            {
                "area_name": a["label"],
                "cust_a": {"masked": True, "val": 4} if v == "masked" else {"val": v},
            }
            for a, v in zip(tiny["areas"], values)
        ]
        summary = {
            "summaryFileData": {
                "date_generated": stamp(t),
                "total_cust_a": values[-1],
                "total_outages": 3,
            }
        }
        report = {
            "file_data": {
                "areas": [{"area_name": "NSP", "cust_a": values[-1], "areas": children}]
            }
        }
        try:
            r = pair(tiny, t.strftime("%Y_%m_%d_%H_%M_%S"), summary, report)
        except ValueError:
            if len(values) != 3:
                continue
            raise
        j.add("outages", t, r)


def simulate(root):
    j = Journal(root)
    peaks = [
        94,
        1400,
        28,
        0,
        173,
        3410,
        0,
        46,
        210,
        5213,
        630,
        26,
        0,
        7,
        2840,
        90,
        184,
        310,
        0,
        34,
        504,
        8,
        732,
        11,
        87,
        296,
        1170,
        1730,
        0,
        402,
        30,
        846,
        2390,
    ]
    for step in range(-1008, 1):
        if -250 < step < -242:
            continue
        t = END + step * HOUR / 6
        areas = {}
        for i, a in enumerate(catalog["areas"]):
            n = round(
                peaks[i]
                * (
                    0.06
                    + 0.94 * math.exp(-(((step + 6) / 31) ** 2))
                    + 0.4 * math.exp(-(((step + 420) / 50) ** 2))
                )
                * (1 + 0.12 * math.sin(i + step / 7))
            )
            areas[a["id"]] = n
            if step % 6:
                continue
            base = {"area": a["id"], "grid": a["point"]}
            temps = [
                round(1 + 4 * math.cos((step / 6 + h) * math.pi / 12) - i % 5, 1)
                for h in range(73)
            ]
            gusts = [
                round(
                    33
                    + 12 * math.sin(h / 4 + i)
                    + 39 * math.exp(-(((step / 6 + h - 7) / 9) ** 2))
                )
                for h in range(73)
            ]
            j.add(
                "current",
                t,
                dict(
                    base,
                    valid_at=stamp(t),
                    temp_c=temps[0],
                    gust_kmh=gusts[0],
                    interval_s=900,
                ),
            )
            if step == 0:
                vals = [
                    temps[1:],
                    gusts[1:],
                    [0.3 if v < 0 and h < 13 else 0 for h, v in enumerate(temps[1:])],
                    [0.7 if v >= 0 and h < 13 else 0 for h, v in enumerate(temps[1:])],
                ]
                j.add(
                    "forecast",
                    t,
                    dict(
                        base,
                        start=stamp(t + HOUR),
                        model="best_match",
                        issued_at=None,
                        **dict(zip(fields, vals)),
                    ),
                )
        total = sum(areas.values())
        areas.update(goshen="masked", mabou=None)
        j.add(
            "outages",
            t,
            {
                "directory": t.strftime("%Y_%m_%d_%H_%M_%S"),
                "generated_at": stamp(t),
                "areas": areas,
                "customers": total,
                "outages": total // 79,
            },
        )
