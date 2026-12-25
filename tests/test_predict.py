import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tracker import core, predict

T = core.instant("2026-12-25T18:35:00Z")
POINT = predict.MODEL["counties"][0]


def sample(point=POINT):
    t = T.replace(minute=0)
    hours = {
        "time": [(t + i * core.HOUR).strftime("%Y-%m-%dT%H:%M") for i in range(192)]
    }
    for k, v in zip(predict.VARS, [55, 0, 1, 359, 0.5]):
        hours[k] = [v] * 192
    return {
        "latitude": point["latitude"],
        "longitude": point["longitude"],
        "utc_offset_seconds": 0,
        "hourly_units": dict(zip(predict.VARS, ["km/h", "°C", "mm", "°", "cm"])),
        "hourly": hours,
    }


class TestOutlook(unittest.TestCase):
    def test_reference(self):
        rows = core.parse(Path("config/2026-12-26T06.json").read_text())
        values = {
            r["county"]: predict.score(predict.MODEL, r, "direction") for r in rows
        }
        self.assertEqual(len(values), 18)
        self.assertAlmostEqual(values["Halifax"], 0.148843908, places=6)
        self.assertAlmostEqual(values["Lunenburg"], 0.04071162, places=6)
        self.assertEqual(
            set(predict.COMMUNITIES), {a["id"] for a in core.catalog["areas"]}
        )

    def test_capture(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with patch.object(
                predict,
                "fetch",
                side_effect=[sample(a) for a in predict.MODEL["counties"]],
            ) as fetch:
                predict.collect(root, lambda: T)
                predict.collect(root, lambda: T)
                self.assertEqual(fetch.call_count, 18)
            view = predict.public(root, T)
            self.assertEqual(len(view["counties"]), 18)
            self.assertTrue(
                all(len(c["windows"]) == 28 for c in view["counties"].values())
            )
            self.assertFalse(predict.public(root, T - core.HOUR)["counties"])
            self.assertFalse(predict.public(root, T + 8 * core.DAY)["counties"])

    def test_alignment(self):
        obj = sample()
        h = obj["hourly"]
        h["wind_gusts_10m"][6] = 160
        h["wind_gusts_10m"][12] = 80
        h["wind_gusts_10m"][13] = 110
        h["snowfall"][13] = None
        h["temperature_2m"][20] = None
        r = predict.series(POINT, obj, T)
        self.assertEqual(r["start"], "2026-12-26T00:00:00Z")
        self.assertEqual(r["windows"][0][1:], [80, 3])
        self.assertEqual(r["windows"][1][1:], [110, None])
        self.assertIsNone(r["windows"][2])
        self.assertEqual(r["windows"][-1][1:], [55, 3])
        h["time"][1] = h["time"][0]
        with self.assertRaises(ValueError):
            predict.series(POINT, obj, T)
