"""Research question from the plan: how much does accuracy on real(-looking) farm images improve after N farmer taps?

Simulation: the val_field images stand in for "photos tapped by farmers" (farm-camera look, labelled).
We fine-tune the model on N of them (plus a replay sample of old training images so it does not forget),
then score on test_field - images the model has never seen. Repeated with 10% wrong taps to mimic careless farmers.
"""
from __future__ import annotations

import argparse
import copy
import json
import random
import sys
from pathlib import Path

import numpy as np
import torch
import torch.nn as nn
from torch.utils.data import ConcatDataset, Subset

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src import config as C  # noqa: E402
from src.data import ThreadLoader, WildlifeDataset, eval_tf, gpu_train_prep, train_tf  # noqa: E402
from src.evaluate import predict_probs, summarise  # noqa: E402
from src.models import build  # noqa: E402
from src.tiers import alert_metrics  # noqa: E402

NS = [0, 25, 50, 100, 200, 400]


class Noisy(torch.utils.data.Dataset):
    def __init__(self, base, idx, noise, rng):
        self.base, self.idx = base, idx
        self.flip = {i: (rng.randrange(len(C.CLASSES)) if rng.random() < noise else None) for i in idx}

    def __len__(self):
        return len(self.idx)

    def __getitem__(self, k):
        x, y = self.base[self.idx[k]]
        return x, (self.flip[self.idx[k]] if self.flip[self.idx[k]] is not None else y)


def run(model_name: str, thresholds: dict, noise: float, seed: int) -> list[dict]:
    rng = random.Random(seed)
    base = build(model_name, pretrained=False)
    base.load_state_dict(torch.load(C.ARTIFACTS_DIR / "models" / f"{model_name}.pt", map_location="cpu"))
    pool = WildlifeDataset("val_field", train_tf(p_degrade=0.0))
    test = WildlifeDataset("test_field", eval_tf())
    replay_ds = WildlifeDataset("train", train_tf())
    order = list(range(len(pool)))
    rng.shuffle(order)
    out = []
    for n in NS:
        model = copy.deepcopy(base).cuda()
        if n > 0:
            ds = ConcatDataset([Noisy(pool, order[:n], noise, rng), Subset(replay_ds, rng.sample(range(len(replay_ds)), 600))])
            dl = ThreadLoader(ds, batch_size=32, shuffle=True, threads=6)
            opt = torch.optim.AdamW(model.parameters(), lr=1e-4, weight_decay=1e-2)
            crit = nn.CrossEntropyLoss(label_smoothing=0.1)
            model.train()
            for _ in range(4):
                for x, y in dl:
                    with torch.autocast("cuda"):
                        loss = crit(model(gpu_train_prep(x.cuda())), y.cuda())
                    opt.zero_grad()
                    loss.backward()
                    opt.step()
        p, y = predict_probs(model, test)
        s, a = summarise(p, y), alert_metrics(p, y, thresholds)
        out.append({"n_taps": n, "noise": noise, "accuracy": s["accuracy"], "macro_f1": s["macro_f1"],
                    "tier3_recall": a["tier3_recall"], "false_alarm_rate": a["false_alarm_rate_harmless"]})
        print(out[-1], flush=True)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    a = ap.parse_args()
    th = {int(k): v for k, v in json.loads((C.ARTIFACTS_DIR / "thresholds.json").read_text())["thresholds"].items()}
    result = {"model": a.model, "evaluated_on": "test_field", "runs": {
        "clean_taps": run(a.model, th, 0.0, C.SEED), "10pct_wrong_taps": run(a.model, th, 0.10, C.SEED)}}
    (C.ARTIFACTS_DIR / "tap_to_teach_experiment.json").write_text(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
