"""Step 1 - train several backbones on identical data and compare accuracy / speed / size.

Usage: python scripts/03_train_benchmark.py [--epochs 10] [--models a b c]
Outputs: artifacts/models/<name>.pt, artifacts/probs/<name>_<split>.npz, artifacts/benchmark.json
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
import torch
import torch.nn as nn


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src import config as C  # noqa: E402
from src.data import WildlifeDataset, ThreadLoader, class_balanced_weights, eval_tf, gpu_train_prep, train_tf  # noqa: E402
from src.evaluate import predict_probs, summarise  # noqa: E402
from src.models import REGISTRY, build  # noqa: E402


def cpu_latency_ms(model, runs=30) -> float:
    model = model.eval().cpu()
    x = torch.randn(1, 3, C.IMG_SIZE, C.IMG_SIZE)
    torch.set_num_threads(4)
    with torch.no_grad():
        for _ in range(5):
            model(x)
        t = time.perf_counter()
        for _ in range(runs):
            model(x)
    return (time.perf_counter() - t) / runs * 1000


def train_one(name: str, epochs: int, device: str, bs: int = 64) -> dict:
    torch.manual_seed(C.SEED)
    train_ds = WildlifeDataset("train", train_tf())
    val_ds = WildlifeDataset("val", eval_tf())
    val_f = WildlifeDataset("val_field", eval_tf())
    # class-balanced draw: each epoch samples len(train) indices with probability ~ 1/class_count
    weights = class_balanced_weights(train_ds.targets)
    draw = lambda: torch.multinomial(weights, len(train_ds), replacement=True).tolist()  # noqa: E731
    dl = ThreadLoader(train_ds, batch_size=bs, indices=draw(), shuffle=False, drop_last=True)

    model = build(name).to(device)
    opt = torch.optim.AdamW(model.parameters(), lr=5e-4, weight_decay=1e-2)
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, max_lr=1e-3, total_steps=epochs * len(dl), pct_start=0.15)
    crit = nn.CrossEntropyLoss(label_smoothing=0.1)
    scaler = torch.amp.GradScaler()
    best, best_state, t0 = -1.0, None, time.time()

    for ep in range(epochs):
        dl.indices = draw()
        model.train()
        tot = 0.0
        for x, y in dl:
            x, y = x.to(device, non_blocking=True), y.to(device, non_blocking=True)
            with torch.autocast(device_type="cuda"):
                loss = crit(model(gpu_train_prep(x)), y)
            opt.zero_grad(set_to_none=True)
            scaler.scale(loss).backward()
            scaler.step(opt)
            scaler.update()
            sched.step()
            tot += loss.item()
        pv, yv = predict_probs(model, val_ds, device)
        pf, yf = predict_probs(model, val_f, device)
        score = (summarise(pv, yv)["macro_f1"] + summarise(pf, yf)["macro_f1"]) / 2  # clean AND field must be good
        print(f"[{name}] ep{ep+1}/{epochs} loss={tot/len(dl):.3f} val_f1(clean+field)={score:.4f}", flush=True)
        if score > best:
            best, best_state = score, {k: v.detach().cpu().clone() for k, v in model.state_dict().items()}

    model.load_state_dict(best_state)
    (C.ARTIFACTS_DIR / "models").mkdir(parents=True, exist_ok=True)
    (C.ARTIFACTS_DIR / "probs").mkdir(parents=True, exist_ok=True)
    torch.save(best_state, C.ARTIFACTS_DIR / "models" / f"{name}.pt")

    result = {"model": name, "role": REGISTRY[name][2], "epochs": epochs, "train_minutes": round((time.time() - t0) / 60, 1),
              "params_m": round(sum(p.numel() for p in model.parameters()) / 1e6, 2),
              "size_mb_fp32": round(sum(p.numel() for p in model.parameters()) * 4 / 1e6, 1)}
    for split in ("val", "val_field", "test", "test_field"):
        p, y = predict_probs(model, WildlifeDataset(split, eval_tf()), device)
        np.savez_compressed(C.ARTIFACTS_DIR / "probs" / f"{name}_{split}.npz", probs=p, y=y)
        result[split] = summarise(p, y)
    result["cpu_latency_ms"] = round(cpu_latency_ms(model), 1)
    return result


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--epochs", type=int, default=10)
    ap.add_argument("--models", nargs="+", default=list(REGISTRY))
    a = ap.parse_args()
    out = C.ARTIFACTS_DIR / "benchmark.json"
    results = json.loads(out.read_text()) if out.exists() else {}
    for name in a.models:
        results[name] = train_one(name, a.epochs, "cuda")
        r = results[name]
        print(f"== {name}: test acc {r['test']['accuracy']:.3f} f1 {r['test']['macro_f1']:.3f} | "
              f"field acc {r['test_field']['accuracy']:.3f} | {r['cpu_latency_ms']} ms | {r['size_mb_fp32']} MB", flush=True)
        out.write_text(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
