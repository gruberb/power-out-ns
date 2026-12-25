import csv
import gzip
import io
import sqlite3
import tempfile
import unittest
from pathlib import Path
from zoneinfo import ZoneInfo

from tracker import core, demo, live, shadow
from tracker.analysis import ingest
from tracker.build import build


class Tests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_fixture(self):
        journal = self.root / "journal"
        for _ in range(2):
            demo.fixtures(Path("tests/fixtures"), journal)
        records = list(core.rows(journal, demo.tiny))
        self.assertEqual(len(records), 3)
        last = records[-1][1]
        self.assertEqual(last["customers"], 52)
        self.assertEqual(last["areas"]["sydney"], "masked")
        build(journal, self.root / "site")

    def test_invalid(self):
        for raw in ["NaN", "1e999", '{"a":1,"a":2}']:
            with self.assertRaises(ValueError):
                core.parse(raw)
        for v in [True, 1.5, -1, 2000001, {"masked": 0, "val": 3}]:
            with self.assertRaises(ValueError):
                core.count(v)
        for v in ["../", "2026_02_31_00_00_00"]:
            with self.assertRaises(ValueError):
                core.directory(v)
        with self.assertRaises(ValueError):
            live.read(io.BytesIO(gzip.compress(b"0" * 501)), 500)
        self.assertIsNone(
            live.Direct().redirect_request(None, None, None, None, None, None)
        )

    def test_weather(self):
        t = demo.END.replace(microsecond=1234)
        times = [(t + i * core.HOUR).strftime("%Y-%m-%dT%H:%M") for i in range(73)]
        for a in demo.tiny["areas"]:
            x, y = a["point"]
            obj = {
                "latitude": y,
                "longitude": x,
                "utc_offset_seconds": 0,
                "hourly_units": dict(zip(live.variables, live.units)),
                "hourly": dict(
                    time=times, **{v: [None] + [1] * 72 for v in live.variables}
                ),
            }
            r = live.weather(a, obj, t, "forecast")
            self.assertEqual(r["start"], "2026-01-15T19:00:00Z")
            for update in [
                {"longitude": y, "latitude": x},
                {"hourly_units": {"temperature_2m": "F"}},
                {"hourly": dict(obj["hourly"], time=times[:-1])},
            ]:
                with self.assertRaises(ValueError):
                    live.weather(a, dict(obj, **update), t, "forecast")
            with self.assertRaises(ValueError):
                live.weather(a, obj, t + core.HOUR, "forecast")

    def test_week(self):
        journal = self.root / "week"
        demo.simulate(journal)
        build(journal, self.root / "out", True)
        base = self.root / "out/data/v1"
        self.assertLess((base / "current.json").stat().st_size, 32768)
        self.assertLess(
            max(p.stat().st_size for p in (base / "forecast").glob("*")), 16384
        )
        files = sorted(base.glob("history/*/halifax.json"))
        self.assertEqual(len(files), 8)
        self.assertLess(sum(p.stat().st_size for p in files), 131072)
        expected = [
            row[1] for p in files for row in core.parse(p.read_text())["counts"]
        ]
        db = self.root / "analysis.sqlite"
        for _ in range(2):
            ingest(journal, db)
            conn = sqlite3.connect(db)
            self.assertEqual(
                [
                    r[0]
                    for r in conn.execute(
                        "SELECT a.customers FROM area_counts a JOIN snapshots USING(directory) WHERE area='halifax' ORDER BY generated_at"
                    )
                ],
                expected,
            )
            self.assertEqual(
                conn.execute("SELECT count(*) FROM forecast_hours").fetchone()[0],
                33 * 72,
            )
            conn.close()

    def test_time(self):
        zone = ZoneInfo("America/Halifax")
        for s, h in [("2026-03-08T06:00:00Z", 3), ("2026-11-01T05:00:00Z", 1)]:
            self.assertEqual(core.instant(s).astimezone(zone).hour, h)

    def test_direction(self):
        n, e = shadow.direction([359, 1])
        self.assertGreater(n, 0.99)
        self.assertAlmostEqual(e, 0)

    @unittest.skipUnless(
        Path("project-files/research/forecast-example.csv").exists(),
        "local research fixtures only",
    )
    def test_examples(self):
        root = Path("project-files/research")
        for suffix, example, variants in [
            ("", "-example", [None]),
            ("-100", "-100", ["original", "direction", "gust_direction", "combined"]),
        ]:
            m = core.parse((root / f"coefficients{suffix}.json").read_text())
            with (root / f"forecast{example}.csv").open() as f:
                for r in csv.DictReader(f):
                    for v in variants:
                        self.assertAlmostEqual(
                            shadow.score(m, r, v),
                            float(r["p_" + v if v else "experimental_probability"]),
                            delta=0.00001,
                        )
                    self.assertIsNone(
                        shadow.score(m, dict(r, precipitation_mm=None), variants[0])
                    )
                    if suffix:
                        row = dict(r, rain_72h_mm=None)
                        self.assertIsNone(shadow.score(m, row, "combined"))
                        self.assertIsNotNone(shadow.score(m, row, "direction"))

    def test_pair_integrity(self):
        areas = [
            {"area_name": a["label"], "cust_a": {"val": 0}}
            for a in core.catalog["areas"]
        ]
        for a in areas[:3]:
            a["cust_a"] = {"val": 4, "masked": True}
        root = {"area_name": "NSP", "cust_a": 9, "areas": areas}
        summary = {
            "summaryFileData": {
                "total_cust_a": 9,
                "total_outages": 3,
                "date_generated": "2026-01-15T14:00:00-0400",
            }
        }

        def read():
            return core.pair(
                core.catalog,
                "2026_01_15_18_00_00",
                summary,
                {"file_data": {"areas": [root]}},
            )

        r = read()
        self.assertEqual(r["customers"], 9)
        self.assertEqual(list(r["areas"].values()).count("masked"), 3)
        j = core.Journal(self.root)
        j.add("outages", demo.END, r)
        with self.assertRaises(ValueError):
            j.add(
                "outages",
                demo.END,
                dict(
                    r,
                    directory="2026_01_15_17_50_00",
                    generated_at="2026-01-15T17:50:00Z",
                ),
            )
        root["cust_a"] = 8
        with self.assertRaises(ValueError):
            read()
        root["cust_a"] = 9
        areas.append(areas[0])
        with self.assertRaises(ValueError):
            read()
        self.assertEqual(j.latest["customers"], 9)

    def test_live_outlook(self):
        from tracker.retain import retain

        t = demo.END
        j = core.Journal(self.root)
        for a in core.catalog["areas"]:
            x, y = a["point"]
            times = [(t + i * core.HOUR).strftime("%Y-%m-%dT%H:%M") for i in range(73)]
            data = {v: [32.1] * 73 for v in live.variables}
            data["wind_gusts_10m"][70] = None
            obj = {
                "latitude": y,
                "longitude": x,
                "utc_offset_seconds": 0,
                "hourly_units": dict(zip(live.variables, live.units)),
                "hourly": {"time": times, **data},
            }
            j.add("forecast", t, live.weather(a, obj, t, "forecast"))
        retain(self.root, t + 12 * core.DAY)
        build(self.root, self.root / "site", now=t)
        current = self.root / "site/data/v1/current.json"
        self.assertLess(current.stat().st_size, 32768)
        info = core.parse(current.read_text())
        self.assertIsNone(info["demo_at"])
        self.assertEqual(len(info["areas"]), 33)
        detail = core.parse((current.parent / "forecast/halifax.json").read_text())
        self.assertIsNone(detail["gust_kmh"][69])
        self.assertEqual(len(detail["gust_kmh"]), 72)
