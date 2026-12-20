"""Run with the project venv after :app:testDebugUnitTest. No sample data is bundled."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

APP = Path(__file__).resolve().parents[3]
ROOT = APP.parents[1]
sys.path.insert(0, str(APP / "src/main/python"))
import sppb_bridge as bridge

HEADER = {"format": "sppb-keypoints/1", "num_landmarks": 33, "fps_hint": 0}
MISS = {"frame": 0, "t": 0, "w": 720, "h": 960, "detected": False}


def frame(i, x):
    row = dict(MISS, frame=i, t=i / 30, detected=True)
    for j in range(33):
        row.update({f"p{j}_x": x, f"p{j}_y": j / 40, f"p{j}_v": 0.875})
    return row


class BridgeTest(unittest.TestCase):
    def setUp(self):
        td = TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.path = Path(td.name) / "采集.jsonl"

    def write(self, *rows):
        self.path.write_text("\n".join(map(json.dumps, rows)), encoding="utf-8")

    def analyze(self, **kwargs):
        return json.loads(bridge.analyze(json.dumps({"walk": str(self.path)}), **kwargs))

    def test_android_header_and_misses(self):
        self.write(HEADER, MISS, frame(1, 1.05), frame(2, 0.75))
        frames, w, h, fps = bridge.load_frames(self.path)
        self.assertEqual((len(frames), w, h), (3, 720, 960))
        self.assertIsNone(frames[0].keypoints)
        self.assertEqual(frames[1].keypoints[32].x, 1.05)
        self.assertEqual(frames[1].keypoints[32].visibility, 0.875)
        self.assertAlmostEqual(fps, 30)

    def test_bad_input_is_not_scored(self):
        bad = frame(1, 0.6)
        del bad["p32_y"]
        for rows in [[], [HEADER], [HEADER, MISS], [HEADER, bad], [HEADER, HEADER],
                     [dict(HEADER, format="sppb-keypoints/2")], [frame(2, 0.9), frame(1, 0.8)]]:
            self.write(*rows)
            with self.subTest(rows=len(rows)):
                self.assertFalse(self.analyze()["ok"])

    def test_walk_calibration_and_missing_project(self):
        self.write(HEADER, *(frame(i, 1.0 - i / 120) for i in range(121)))
        res = json.loads(bridge.analyze(json.dumps({"walk": str(self.path), "sts": str(self.path) + ".missing"}),
                                       "test", 4, 0.8, 0.2))
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["meta"]["walk_line_source"], "user")
        self.assertEqual(res["meta"]["items"]["walk"]["lines"]["x_from"], 576)
        self.assertEqual(res["report"]["tested_items"], ["walk"])
        self.assertEqual(res["report"]["full"], 4)
        self.assertFalse(res["report"]["items_by_kind"]["sts"]["scored"])
        self.assertFalse(self.analyze(walk_point_a=0.5, walk_point_b=0.5)["ok"])

    def test_walk_direction_and_distance(self):
        self.write(HEADER, *(frame(i, 1.0 - i / 120) for i in range(121)))
        for a, b in [(0.2, 0.8), (1.1, 0.2), (0.75, -1), (0.5, 0.499)]:
            self.assertFalse(self.analyze(walk_point_a=a, walk_point_b=b)["ok"])
        for dist in [0.25, 25, float("inf")]:
            self.assertFalse(self.analyze(walk_dist_m=dist)["ok"])
        short = self.analyze(walk_dist_m=3)
        detail = short["report"]["items_by_kind"]["walk"]["detail"]
        self.assertEqual(detail["lines"]["dist_m"], 3)
        self.assertAlmostEqual(detail["speed"] * detail["duration"], 3, places=3)
        self.assertIn("不能作为标准 4 米成绩", "".join(short["report"]["notes"]))

    def test_zero_duration_walk_rejected(self):
        self.write(HEADER, *(frame(i, 0.01) for i in range(30)))
        self.assertFalse(self.analyze()["ok"])

    def test_core_sources_are_in_sync(self):
        for src in (ROOT / "sppb_core").glob("*.py"):
            self.assertEqual(src.read_bytes(), (APP / "src/main/python/sppb_core" / src.name).read_bytes(), src.name)

    def test_real_kotlin_writer_matches_legacy_reference(self):
        folders = (ROOT / "_diag/jsonl", APP / "build/verification/captures")
        if not (folders[0] / "sts.jsonl").exists():
            self.skipTest("No private fixtures available")
        outputs = []
        for directory in folders:
            paths = {k: str(directory / f"{k}.jsonl") for k in ("sts", "balance", "walk")}
            res = json.loads(bridge.analyze(json.dumps(paths), "test"))
            self.assertTrue(res["ok"], res)
            report = res["report"]
            # The first rising movement now counts. This fixture crosses 11.19 s.
            detail = report["items_by_kind"]["sts"]["detail"]
            self.assertEqual(detail["timing"], "rise-to-upright-v1")
            self.assertAlmostEqual(detail["onset"], 5.698, delta=.04)
            self.assertAlmostEqual(detail["upright"], 17.128, delta=.04)
            self.assertAlmostEqual(detail["total_seconds"], 11.43, delta=.05)
            self.assertEqual((report["total"], report["full"]), (9, 12))
            self.assertEqual([report["items_by_kind"][k]["score"] for k in paths], [3, 2, 4])
            self.assertEqual([res["meta"]["items"][k]["frames"] for k in paths], [775, 1110, 433])
            outputs.append((report["items"], report["quality"], res["meta"]))
        self.assertEqual(outputs[0], outputs[1])


if __name__ == "__main__":
    unittest.main()
