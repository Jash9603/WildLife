"""Steps 2+3: tier logic and cost-sensitive thresholds for the chosen model.

Thresholds are tuned on val (clean + field-degraded) and reported on the untouched test sets.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src import config as C  # noqa: E402
from src.tiers import alert_metrics, decide, tune_thresholds  # noqa: E402


def load(model: str, split: str):
    d = np.load(C.ARTIFACTS_DIR / "probs" / f"{model}_{split}.npz")
    return d["probs"], d["y"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    a = ap.parse_args()

    pv, yv = load(a.model, "val")
    pf, yf = load(a.model, "val_field")
    pt, yt = np.concatenate([pv, pf]), np.concatenate([yv, yf])
    th = tune_thresholds(pt, yt)
    naive = {1: 0.5, 2: 0.5, 3: 0.5}  # baseline: "alert when a tier is more likely than not"

    report = {"model": a.model, "thresholds": {str(k): v for k, v in th.items()}, "recall_targets": {"3": 0.97, "2": 0.92, "1": 0.85}}
    for split in ("test", "test_field"):
        p, y = load(a.model, split)
        report[split] = {"tuned": alert_metrics(p, y, th), "naive_0.5": alert_metrics(p, y, naive)}
        # alert-tier confusion matrix (rows: true tier, cols: alerted tier)
        tt = np.array([C.tier_of(C.CLASSES[i]) for i in y])
        cm = np.zeros((4, 4), int)
        for a_, t_ in zip(decide(p, th), tt):
            cm[t_, a_] += 1
        report[split]["tier_confusion_rows_true_cols_alert"] = cm.tolist()
    out = C.ARTIFACTS_DIR / "thresholds.json"
    out.write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
