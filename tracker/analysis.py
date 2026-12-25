"""Local SQLite projection of one catalog's journal."""

import sqlite3

from .core import catalog, encode, fields, instant, parse, require, rows

SCHEMA = """
CREATE TABLE IF NOT EXISTS areas(area TEXT PRIMARY KEY,catalog,label,lon,lat,source);
CREATE TABLE IF NOT EXISTS snapshots(directory TEXT PRIMARY KEY,catalog,generated_at,fetched_at,customers,masked,outages,outages_masked);
CREATE TABLE IF NOT EXISTS area_counts(directory REFERENCES snapshots,area REFERENCES areas,customers,masked,PRIMARY KEY(directory,area));
CREATE TABLE IF NOT EXISTS conditions(area REFERENCES areas,hour,lon,lat,fetched_at,valid_at,interval_s,temp_c,gust_kmh,PRIMARY KEY(area,hour));
CREATE TABLE IF NOT EXISTS forecast_runs(area REFERENCES areas,slot,lon,lat,fetched_at,model,issued_at,PRIMARY KEY(area,slot));
CREATE TABLE IF NOT EXISTS forecast_hours(area,slot,valid_at,temp_c,gust_kmh,snow_cm,rain_mm,PRIMARY KEY(area,slot,valid_at),FOREIGN KEY(area,slot) REFERENCES forecast_runs);
CREATE INDEX IF NOT EXISTS generation ON snapshots(generated_at);
CREATE INDEX IF NOT EXISTS weather ON conditions(area,valid_at);
CREATE INDEX IF NOT EXISTS forecasts ON forecast_hours(area,valid_at);
CREATE TABLE IF NOT EXISTS records(kind,id,payload,PRIMARY KEY(kind,id));
PRAGMA user_version=1;
"""


def epoch(t):
    return int(instant(t).timestamp())


def split(x):
    return (None, 1) if x == "masked" else (x, 0)


def ingest(root, path):
    require(parse((root / "catalog/ns1.json").read_text()) == catalog, "wrong catalog")
    db = sqlite3.connect(path)
    try:
        db.execute("PRAGMA foreign_keys=ON")
        db.executescript(SCHEMA)
        with db:
            for a in catalog["areas"]:
                db.execute(
                    "INSERT OR IGNORE INTO areas VALUES(?,?,?,?,?,?)",
                    (
                        a["id"],
                        catalog["version"],
                        a["label"],
                        *a["point"],
                        catalog["source"],
                    ),
                )
            for k, r, key in rows(root):
                identity = k, encode(key)
                previous = db.execute(
                    "SELECT payload FROM records WHERE kind=? AND id=?", identity
                ).fetchone()
                if previous:
                    require(previous[0] == encode(r), f"conflicting {k} {key}")
                    continue
                db.execute("INSERT INTO records VALUES(?,?,?)", (*identity, encode(r)))
                t = epoch(r["fetched_at"])
                if k == "outages":
                    db.execute(
                        "INSERT INTO snapshots VALUES(?,?,?,?,?,?,?,?)",
                        (
                            key,
                            r["catalog"],
                            epoch(r["generated_at"]),
                            t,
                            *split(r["customers"]),
                            *split(r["outages"]),
                        ),
                    )
                    db.executemany(
                        "INSERT INTO area_counts VALUES(?,?,?,?)",
                        [(key, a, *split(x)) for a, x in r["areas"].items()],
                    )
                else:
                    slot = (key[0], key[1] * (21600 if k == "forecast" else 3600))
                    values = (*slot, *r["grid"], t)
                    if k == "current":
                        db.execute(
                            "INSERT INTO conditions VALUES(?,?,?,?,?,?,?,?,?)",
                            (
                                *values,
                                epoch(r["valid_at"]),
                                r["interval_s"],
                                r["temp_c"],
                                r["gust_kmh"],
                            ),
                        )
                    else:
                        db.execute(
                            "INSERT INTO forecast_runs VALUES(?,?,?,?,?,?,?)",
                            (*values, r["model"], r["issued_at"]),
                        )
                        db.executemany(
                            "INSERT INTO forecast_hours VALUES(?,?,?,?,?,?,?)",
                            [
                                (
                                    *slot,
                                    epoch(r["start"]) + i * 3600,
                                    *(r[f][i] for f in fields),
                                )
                                for i in range(72)
                            ],
                        )
            require(
                db.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
                and not db.execute("PRAGMA foreign_key_check").fetchall(),
                "database integrity failure",
            )
    finally:
        db.close()
