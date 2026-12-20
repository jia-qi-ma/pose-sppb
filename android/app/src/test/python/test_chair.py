"""Chair timing on synthetic, non-identifying trajectories and malformed captures."""
from pathlib import Path
import sys
import json
import unittest
import tempfile

import numpy as np

APP = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(APP / "src/main/python"))
import sppb_bridge as bridge
from sppb_core import adaptive, chair, sts
from sppb_core.landmarks import Landmark, Keypoints
from sppb_core.framesource import PoseFrame


def signals(t, size=1., cycles=5):
    # Each 2.5 s cycle has a 0.5 s rise from t=1 and a 0.5 s descent.
    phase = t % 2.5
    raised = np.minimum((phase-1.)/.5, (2.5-phase)/.5).clip(0, 1)
    raised[t >= cycles * 2.5] = 0.
    def scale(v):
        return .5 + (np.broadcast_to(v, t.shape) - .5) * size
    return chair.Tracks(scale(.60-.18*raised), scale(.36-.16*raised),
                        scale(.66-.02*raised), scale(.91), scale(.26-.15*raised))


def pose_frames(t, traces, hidden=()):
    result = []
    for i, sec in enumerate(t):
        p = [Landmark(.5, .6, 1.) for _ in range(33)]
        for j, track in ((0, traces.nose), (11, traces.shoulder), (12, traces.shoulder),
                         (23, traces.hip), (24, traces.hip), (25, traces.knee),
                         (26, traces.knee), (27, traces.ankle), (28, traces.ankle)):
            p[j] = Landmark(.48 if j % 2 else .52, float(track[i]), 0. if j in hidden else 1.)
        result.append(PoseFrame(i, float(sec), Keypoints(p)))
    return result


class ChairProtocolTest(unittest.TestCase):
    def test_rise_and_upright_are_source_frames_and_include_first_ascent(self):
        for fps in (5, 10, 15, 20, 30, 60):
            t = np.arange(13*fps)/fps
            tracks = signals(t)
            old = adaptive.chair_series(t, tracks.hip)
            r = chair.analyze(t, tracks)
            self.assertTrue(r.onset in t)
            self.assertAlmostEqual(r.onset, 1.05, delta=1/fps+.001)
            self.assertAlmostEqual(r.rep_times[-1], 11.45, delta=1/fps+.001)
            self.assertGreater(r.total_seconds, old.total_seconds)
            self.assertAlmostEqual(r.total_seconds, r.rep_times[-1]-r.onset, places=3)
            self.assertEqual(r.score, sts.score(r.total_seconds))
            self.assertEqual(r.as_dict()["timing"], chair.TIMING)
            np.testing.assert_array_equal(t[r.rep_frames], r.rep_times)

    def test_scale_and_absolute_clock_do_not_change_the_interval(self):
        t = np.arange(260)/20
        ref = chair.analyze(t, signals(t))
        for size in (.18, .30, .9, 1.):
            r = chair.analyze(t+1300, signals(t, size))
            self.assertAlmostEqual(r.total_seconds, ref.total_seconds, delta=.11)
            self.assertEqual(r.score, ref.score)

    def test_variable_cadence_and_missing_midrise_observations(self):
        t = np.r_[np.arange(0, 3, 1/30), np.arange(3, 8, .1), np.arange(8, 13, 1/15)]
        result = chair.analyze(t, signals(t))
        self.assertAlmostEqual(result.total_seconds, 10.4, delta=.16)
        tracks = signals(t)
        tracks.hip[np.argmin(abs(t - 1.2))] = np.nan
        with self.assertRaises(chair.ChairReview) as ctx:
            chair.analyze(t, tracks)
        self.assertEqual(ctx.exception.reason, "capture")

    def test_no_body_scale_available(self):
        t = np.arange(260)/20
        with self.assertRaises(chair.ChairReview) as ctx:
            chair.analyze(t, signals(t, size=.05))
        self.assertEqual(ctx.exception.reason, "capture")

    def test_camera_translation_alone_cannot_pass(self):
        t = np.arange(260)/20
        base = signals(t)
        shift = base.hip - .60
        moving = chair.Tracks(base.hip, .36+shift, .66+shift, .91+shift, .26+shift)
        with self.assertRaises(chair.ChairReview) as ctx:
            chair.analyze(t, moving)
        self.assertEqual(ctx.exception.reason, "motion")

    def test_movement_disagreement_and_missing_landmarks_are_distinct(self):
        t = np.arange(260)/20
        a = signals(t)
        for idx in ("knee", "shoulder"):
            b = signals(t)
            getattr(b, idx)[:] = a.hip if idx == "knee" else .4
            with self.assertRaises(chair.ChairReview) as ctx:
                chair.analyze(t, b)
            self.assertEqual(ctx.exception.reason, "motion")
        for hidden in ((23,24), (25,26), (11,12), (27,28), (0,)):
            with self.assertRaises(chair.ChairReview) as ctx:
                chair.analyze_frames(pose_frames(t, a, hidden))
            self.assertEqual(ctx.exception.reason, "capture")

    def test_incomplete_cycles_and_long_gaps_do_not_create_zero_scores(self):
        t = np.arange(260)/20
        with self.assertRaises(chair.ChairReview) as ctx:
            chair.analyze(t, signals(t, cycles=4))
        self.assertEqual(ctx.exception.reason, "motion")
        tracks = signals(t)
        tracks.hip[70:110] = np.nan
        with self.assertRaises(chair.ChairReview) as ctx:
            chair.analyze(t, tracks)
        self.assertEqual(ctx.exception.reason, "capture")

    def test_normalized_tracks_are_not_persisted_as_new_pixel_coordinates(self):
        t = np.arange(260)/20
        frames = pose_frames(t, signals(t))
        original = frames[20].keypoints[23].y
        result = chair.analyze_frames(frames)
        self.assertEqual(frames[20].keypoints[23].y, original)
        self.assertEqual(result.stand_count, 5)
        self.assertEqual(len(result.as_dict()["rep_times"]), 5)

    def test_bridge_preserves_review_explanation_and_omits_item_from_score(self):
        t = np.arange(260)/20
        with tempfile.TemporaryDirectory() as d:
            file = Path(d)/"sts.jsonl"
            for hidden in ((), (25,26)):
                with file.open("w",encoding="utf-8") as stream:
                    for f in pose_frames(t, signals(t), hidden):
                        print(json.dumps(dict(t=f.t, frame=f.index, width=720, height=960,
                            points=[dict(x=p.x,y=p.y,v=p.visibility) for p in f.keypoints])),file=stream)
                data = json.loads(bridge.analyze(json.dumps({"sts":str(file)})))
                if hidden:
                    self.assertFalse(data["ok"])
                    self.assertIn("画面不足",data["errors"]["sts"])
                    self.assertNotIn("report",data)
                else:
                    self.assertTrue(data["ok"],data)
                    detail = data["report"]["items_by_kind"]["sts"]["detail"]
                    self.assertEqual(detail["timing"], chair.TIMING)
                    self.assertAlmostEqual(detail["upright"] - detail["onset"], detail["total_seconds"], places=3)
                    self.assertEqual(data["meta"]["items"]["sts"]["timing"], chair.TIMING)
