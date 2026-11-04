from __future__ import annotations

import numpy as np
import torch
from sklearn.metrics import f1_score
from .data import ThreadLoader

from . import config as C


@torch.no_grad()
def predict_probs(model, dataset, device="cuda", batch_size=128, workers=2):
    model.eval().to(device)
    dl = ThreadLoader(dataset, batch_size=batch_size)
    probs, ys = [], []
    for x, y in dl:
        with torch.autocast(device_type="cuda", enabled=device == "cuda"):
            p = torch.softmax(model(x.to(device)).float(), 1)
        probs.append(p.cpu().numpy())
        ys.append(y.numpy())
    return np.concatenate(probs), np.concatenate(ys)


def summarise(probs: np.ndarray, y: np.ndarray) -> dict:
    pred = probs.argmax(1)
    per_class = {}
    for i, c in enumerate(C.CLASSES):
        m = y == i
        per_class[c] = float((pred[m] == i).mean()) if m.any() else None
    return {
        "accuracy": float((pred == y).mean()),
        "macro_f1": float(f1_score(y, pred, average="macro")),
        "per_class_recall": per_class,
    }
