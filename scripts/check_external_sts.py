"""Offline engineering check using CNR-STIIMA SPPBdataset ststandSet.mat.

Obtain the file from the authors. See android/docs/ADAPTIVE.md for attribution,
coordinate and timing assumptions. No records or identifiers are written.
"""
import argparse
from collections import Counter
from pathlib import Path
import random
import sys

import numpy as np
from scipy.io import loadmat

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sppb_core import adaptive, sts


def read_trials(path, split):
    rows = loadmat(path, variable_names=["ststandSet"], squeeze_me=True,
                   struct_as_record=False)["ststandSet"]
    rows = [r for r in rows if r[3] >= 65]
    ids = sorted({str(r[0]) for r in rows})
    random.Random(42).shuffle(ids)
    holdout = set(ids[:len(ids)//3])
    for row in rows:
        if split != "all" and (str(row[0]) in holdout) != (split == "holdout"):
            continue
        # OpenPose right and left hip IDs, central camera only. Use author-supplied
        # exampleSPPB.m axis convention. Never invent missing joints or confidences.
        values = []
        for pts in row[5].skeletonJointsCx:
            hips = {int(p[3]): float(p[1]) for p in np.atleast_2d(pts)
                    if len(p) == 4 and p[2] > 0 and p[3] in (9, 12)}
            values.append((hips[9] + hips[12]) / (2 * .5111 * 480) if len(hips) == 2 else np.nan)
        yield int(row[4]), np.asarray(values)

def evaluate(trials, fps, method):
    counts = Counter()
    deviations = []

    def run(times, y):
        try:
            return method(times, y)
        except (sts.STSError, ValueError):
            return None

    for label, y in trials:
        counts["records"] += 1
        counts["label_zero"] += int(label == 0)
        times = np.arange(len(y)) / fps
        full = run(times, y)
        if full is None:
            continue
        counts["scored"] += 1
        counts["exact_label"] += int(full.score == label)
        counts["scored_when_zero"] += int(label == 0)
        for offset in (0, 1):
            counts["half_rate_attempts"] += 1
            reduced = run(times[offset::2], y[offset::2])
            if reduced is not None:
                counts["half_rate_scored"] += 1
                counts["half_rate_same_score"] += int(full.score == reduced.score)
                deviations.append(abs(full.total_seconds - reduced.total_seconds))
    result = {key: counts[key] for key in (
        "records", "label_zero", "scored", "scored_when_zero", "exact_label",
        "half_rate_attempts", "half_rate_scored", "half_rate_same_score")}
    result["median_abs_seconds"] = round(float(np.median(deviations)), 4) if deviations else None
    return result


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("mat", type=Path, help="local ststandSet.mat from ispstiima/SPPBdataset")
    ap.add_argument("--split", choices=["development", "holdout", "all"], default="development")
    ap.add_argument("--fps", type=float, default=20.0, help="nominal rate, per-frame timestamps unavailable")
    args = ap.parse_args()
    if not 10 <= args.fps <= 120:
        ap.error("Expected a nominal rate between 10 and 120 Hz")
    trials = list(read_trials(args.mat, args.split))
    print("age >= 65; central camera;", args.split, "nominal Hz", args.fps)
    for name, method in (("legacy", sts.analyze_series), ("adaptive", adaptive.chair_series)):
        print(name, evaluate(trials, args.fps, method))


if __name__ == "__main__":
    main()
