"""Regression tests for irregular clocks and missing observations. No patient data needed."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

APP = Path(__file__).resolve().parents[3]
ROOT = APP.parents[1]
sys.path.insert(0, str(APP / "src/main/python"))
import sppb_bridge as bridge
from sppb_core import adaptive, balance, sts, walk
from sppb_core.framesource import PoseFrame
from sppb_core.landmarks import Landmark, Keypoints


def pose(x=.5, y=.5):
    points = [Landmark(x, y, .95) for _ in range(33)]
    points[0] = Landmark(x, .10, .95)
    points[11], points[12] = Landmark(x-.10, .25, .95), Landmark(x+.10, .25, .95)
    for a, b, c, dx in [(27, 29, 31, -.08), (28, 30, 32, .08)]:
        points[a] = Landmark(x+dx, .84, .95)
        points[b] = Landmark(x+dx, .84, .95)
        points[c] = Landmark(x+dx, .92, .95)
    return Keypoints(points)


def walk_frames(t):
    return [PoseFrame(i, float(seconds), pose(.9 - .15 * seconds)) for i, seconds in enumerate(t)]


def chair(t, cycles=5):
    # Confirmed seated at the beginning, no pre-recorded practice rise.
    return np.where(((t % 2.5) > 1) & (t < cycles * 2.5), .36, .61)


class AdaptiveTest(unittest.TestCase):
    def test_time_validation(self):
        for bad in [[], [1], [1, 1, 2], [0, .1, .06], [0, np.nan], [0, np.inf], [0, .5, 1]]:
            with self.assertRaises(ValueError):
                adaptive.rate(bad)
        self.assertAlmostEqual(adaptive.rate(np.arange(50) / 15), 15)

    def test_seated_start_uses_actual_frame_indices_across_rates(self):
        for fps in (5, 8, 10, 15, 24, 30, 60):
            t = np.arange(13 * fps) / fps
            r = adaptive.chair_series(t, chair(t))
            self.assertEqual((r.score, r.stand_count), (4, 5))
            self.assertAlmostEqual(r.total_seconds, 10, delta=1/fps + .04)
            np.testing.assert_array_equal(r.rep_times, t[r.rep_frames])
            with self.assertRaises(sts.STSError):
                adaptive.chair_series(t, chair(t, 4))

    def test_missing_sit_to_stand_is_not_interpolated(self):
        t = np.arange(390) / 30
        y = chair(t)
        y[150:209] = np.nan
        with self.assertRaises(sts.STSError):
            adaptive.chair_series(t, y)
        with self.assertRaises(sts.STSError):
            adaptive.chair_series(t, np.full(len(t), .5))

    def test_variable_rate_uses_seconds_not_frame_index(self):
        t = np.r_[np.arange(0, 2, 1/30), np.arange(2, 4, .1), np.arange(4, 6, 1/15)]
        result, estimated = adaptive.gait(walk_frames(t), 1000, walk.WalkLine(800, 200))
        self.assertAlmostEqual(result.duration, 4, delta=.1)
        self.assertFalse(estimated)
        self.assertEqual(result.score, 4)
        mixed = np.r_[np.arange(0, 5, 1/30), np.arange(5, 10, .1), np.arange(10, 13, 1/15)]
        self.assertAlmostEqual(adaptive.chair_series(mixed, chair(mixed)).total_seconds, 10, delta=.13)

    def test_discontinuous_or_incomplete_walk_never_spans_gap(self):
        lines = walk.WalkLine(800, 200)
        for t in (np.r_[np.arange(0, 2, .05), np.arange(3, 6, .05)], np.arange(2, 6, .05)):
            with self.assertRaises(walk.WalkError):
                adaptive.gait(walk_frames(t), 1000, lines)
        near = walk_frames(np.arange(.75, 6, .05))
        with self.assertRaises(walk.WalkError):
            adaptive.gait(near, 1000, lines)
        self.assertTrue(adaptive.gait(near, 1000, lines, allow_estimate=True)[1])

    def test_walk_finishes_before_return_to_camera(self):
        frames = walk_frames(np.arange(0, 6, .05))
        frames += [PoseFrame(120+i, 6 + i/20, pose(.95)) for i in range(30)]
        r, _ = adaptive.gait(frames, 1000, walk.WalkLine(800, 200))
        self.assertAlmostEqual(r.duration, 4, delta=.06)

    def test_balance_holds_split_at_occlusion(self):
        points = pose()
        for fps in (5, 10, 15, 30, 60):
            frames = [PoseFrame(i, i/fps, points) for i in range(12*fps)]
            self.assertEqual(adaptive.balance_frames(frames, 720, 960).score, 1)
            cut = [f for f in frames if not 5 < f.t < 7]
            b = adaptive.balance_frames(cut, 720, 960)
            self.assertEqual(b.score, 0)
            self.assertLessEqual(max(x.dur for x in b.segments), 5.01)
        with self.assertRaises(ValueError):
            adaptive.balance_frames([PoseFrame(i, i/30, None) for i in range(60)], 720, 960)

    def test_slow_camera_quality_warning_and_missing_item(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/"test.jsonl"
            with path.open("w", encoding="utf-8") as out:
                for f in walk_frames(np.arange(0, 6, .1)):
                    rec = dict(frame=f.index, t=f.t, width=720, height=960,
                               points=[dict(x=p.x, y=p.y, v=p.visibility) for p in f.keypoints])
                    print(json.dumps(rec), file=out)
            res = json.loads(bridge.analyze(json.dumps({"walk": str(path), "balance": str(path)+".missing"}),
                                             "test", 4, .8, .2))
            self.assertEqual(res["report"]["full"], 4)
            self.assertIn("帧率较低", "".join(res["quality"]["walk"]["issues"]))
            self.assertEqual(res["meta"]["analysis"], "time-v1")
            self.assertTrue(res["errors"]["balance"])

    def test_local_captures_at_all_decimation_offsets(self):
        folders = [ROOT / "_diag/device_capture_check", ROOT / "_diag/jsonl"]
        if (ROOT / "_diag/adaptive-verify/walk.jsonl").exists():
            folders.append(ROOT / "_diag/adaptive-verify")
        for folder in folders:
            if not (folder / "sts.jsonl").is_file():
                self.skipTest("Private fixtures not present")
            # The legacy fixture takes about 11.43 s from first rise to last upright,
            # crossing the existing 11.19 s boundary. The other clips remain under it.
            expected_sts = 3 if folder.name == "jsonl" else 4
            for kind, expected in [("walk", 4), ("balance", 2), ("sts", expected_sts)]:
                data, w, h, fps = bridge.load_frames(folder/(kind+".jsonl"))
                lines = bridge._walk_lines(kind, data, w, 4)
                for step in (1, 2, 3):
                    for phase in range(step):
                        r, q = bridge._analyze_one(kind, data[phase::step], w, h, lines, calibrated=False)
                        self.assertEqual(r.score, expected, (kind, step, phase))
                        if kind == "sts":
                            self.assertAlmostEqual(r.total_seconds, r.rep_times[4] - r.onset, places=3)
                            self.assertGreater(r.rep_times[0], r.onset)
                            if folder.name == "jsonl":
                                self.assertAlmostEqual(r.total_seconds, 11.43, delta=.12)
                        if kind == "walk":
                            self.assertAlmostEqual(r.duration, 3.062, delta=.11)
