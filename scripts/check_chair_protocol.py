"""Offline, aggregate-only SPPBdataset checks. No personal data or training output.

Supply the authors' ststandSet.mat. See android/docs/CHAIR.md for assumptions.
The predefined 5 folds isolate participants. There is no model fitting here.
"""
from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import dataclass
import json
from pathlib import Path
import random
import sys

import numpy as np
from scipy.io import loadmat

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sppb_core import adaptive, chair, sts


def load(folder, name):
    key = name + "Set"
    rows = loadmat(folder / (key + ".mat"), variable_names=[key], squeeze_me=True,
                   struct_as_record=False)[key]
    return [row for row in rows if row[3] >= 65]


def central_tracks(entry):
    values = []
    for points in entry.skeletonJointsCx:
        # OpenPose joint IDs, author's central-camera vertical plotting scale.
        pts = {int(p[3]): float(p[1]) / (.5111 * 480) for p in np.atleast_2d(points)
               if len(p) == 4 and p[2] > 0 and 0 < p[1] < .5111 * 480 * 1.05}

        def pair(left, right):
            vals = [pts[i] for i in (left, right) if i in pts]
            return sum(vals) / len(vals) if vals else np.nan

        values.append(((pts.get(9, np.nan) + pts.get(12, np.nan)) / 2,
                       pair(3, 6), pair(10, 13), pair(11, 14), pts.get(1, np.nan)))
    return chair.Tracks(*np.asarray(values, dtype=float).T)


def partitions(rows):
    ids = sorted({str(r[0]) for r in rows})
    random.Random(42).shuffle(ids)
    held = set(ids[:len(ids)//3])
    folds = {key: i % 5 for i, key in enumerate(ids)}
    return [("holdout" if str(r[0]) in held else "development", folds[str(r[0])]) for r in rows]


@dataclass
class Trial:
    label: int
    old: int | None
    new: int | None
    reason: str | None
    slowed: tuple
    split: str
    fold: int


def assess(row, fps, split, fold):
    tracks = central_tracks(row[5])
    t = np.arange(len(tracks.hip)) / fps
    try:
        old = adaptive.chair_series(t, tracks.hip).score
    except (sts.STSError, ValueError):
        old = None
    try:
        result = chair.analyze(t, tracks)
    except (sts.STSError, ValueError) as exc:
        return Trial(int(row[4]), old, None, getattr(exc, "reason", "capture"), (), split, fold)
    slowed = []
    for offset in (0, 1):
        try:
            sample = chair.analyze(t[offset::2], tracks.sample(2, offset))
            slowed.append((sample.score == result.score, abs(sample.total_seconds - result.total_seconds)))
        except (sts.STSError, ValueError):
            slowed.append((False, None))
    return Trial(int(row[4]), old, result.score, None, tuple(slowed), split, fold)


def stats(rows):
    def metrics(pairs):
        diffs = [b-a for a,b in pairs]
        return {"scored": len(pairs), "same": diffs.count(0),
                "mae": round(sum(abs(v) for v in diffs)/len(diffs), 4) if diffs else None,
                "positive_on_zero": sum(a == 0 and b > 0 for a,b in pairs),
                "differences": dict(sorted(Counter(diffs).items()))}
    paired = [r for r in rows if r.old is not None and r.new is not None]
    reruns = [item for r in rows for item in r.slowed]
    comparable = [dt for same, dt in reruns if dt is not None]
    return {
        "records": len(rows), "zero_labels": sum(r.label == 0 for r in rows),
        "old": metrics([(r.label, r.old) for r in rows if r.old is not None]),
        "new": metrics([(r.label, r.new) for r in rows if r.new is not None]),
        "paired_old": metrics([(r.label, r.old) for r in paired]),
        "paired_new": metrics([(r.label, r.new) for r in paired]),
        "review": dict(Counter(r.reason for r in rows if r.reason)),
        "half_rate": {"attempts": len(reruns), "scored": len(comparable),
                      "same": sum(same for same, dt in reruns),
                      "median_delta_s": round(float(np.median(comparable)), 4) if comparable else None},
    }


def report(folder, fps):
    rows = load(folder, "ststand")
    entries = [assess(r, fps, *key) for r, key in zip(rows, partitions(rows))]
    result = {"nominal_fps": fps, "age_min": 65, "participants": len(set(str(r[0]) for r in rows)),
              "all": stats(entries), "folds": [stats([r for r in entries if r.fold == i]) for i in range(5)]}
    for group in ("development", "holdout"):
        result[group] = stats([r for r in entries if r.split == group])
    for task in ("walking", "balance"):
        if not (folder / (task + "Set.mat")).exists():
            continue
        rows = load(folder, task)
        # Input compatibility checks only: no physical course calibration in
        # walkingSet, no separate toe and heel tracks in balanceSet.
        result[task] = {
            "records": len(rows), "participants": len(set(str(r[0]) for r in rows)),
            "central_clips": [sum(hasattr(r[k], "skeletonJointsCx") for r in rows)
                              for k in range(5, len(rows[0]))],
            "comparable": False,
        }
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--fps", type=float, default=20.0)
    args = parser.parse_args()
    if not 10 <= args.fps <= 120:
        parser.error("Expected a nominal rate between 10 and 120 Hz")
    print(json.dumps(report(args.folder, args.fps), indent=2))
