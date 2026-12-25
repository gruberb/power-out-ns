import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tracker import core, predict


class TestOutlook(unittest.TestCase):
    def test_dated_forecast(self):
        t = core.instant("2026-12-25T18:00:00Z")
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            view = predict.public(root, t, {})
            self.assertEqual(
                set(view["communities"]), {a["id"] for a in core.catalog["areas"]}
            )
            p = view["windows"][0]["probabilities"]
            self.assertEqual(len(p), 18)
            self.assertAlmostEqual(p["Halifax"], 0.148843908, places=6)
            self.assertAlmostEqual(p["Lunenburg"], 0.04071162, places=6)
            self.assertEqual(
                predict.public(root, t + 18 * core.HOUR, {})["windows"], []
            )
            self.assertFalse(predict.public(root, t - core.HOUR, {})["windows"])

    def test_capture(self):
        t = core.instant("2026-12-26T00:15:00Z")
        start = core.instant("2026-12-26T12:00:00Z")

        def sample(point):
            hours = {
                "time": [
                    (start + i * core.HOUR).strftime("%Y-%m-%dT%H:%M")
                    for i in range(24)
                ]
            }
            for key, v in zip(predict.VARS, [70, 0, 1, 359]):
                hours[key] = [v] * 24
            return {
                "latitude": point["latitude"],
                "longitude": point["longitude"],
                "utc_offset_seconds": 0,
                "hourly_units": dict(zip(predict.VARS, ["km/h", "°C", "mm", "°"])),
                "hourly": hours,
            }

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            with patch.object(
                predict,
                "fetch",
                side_effect=[sample(a) for a in predict.MODEL["counties"]],
            ) as fetch:
                predict.collect(root, lambda: t)
                predict.collect(root, lambda: t)
                self.assertEqual(fetch.call_count, 18)
            forecast = {
                "start": core.stamp(start + core.HOUR),
                "gust_kmh": [60] * 72,
                "snow_cm": [None] + [1] * 71,
                "fetched_at": core.stamp(t),
            }
            w = predict.public(root, t, {"halifax": forecast})["windows"][-1]
            self.assertEqual(w["start"], core.stamp(start))
            self.assertEqual(w["weather"]["halifax"][:2], [60, None])
            point = predict.MODEL["counties"][0]
            obj = sample(point)
            a = predict.features(point, obj, start)
            self.assertEqual(a["precipitation_mm"], 6)
            obj["hourly"][predict.VARS[0]][7] = 150
            self.assertEqual(predict.features(point, obj, start), a)
            obj["hourly"][predict.VARS[0]][6] = None
            with self.assertRaises(ValueError):
                predict.features(point, obj, start)
