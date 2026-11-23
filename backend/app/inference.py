"""Model loading, prediction, tier decision and Grad-CAM. Self-contained: no import from /ml."""
from __future__ import annotations

import io
import json
import threading

import cv2
import numpy as np
import torch
import torch.nn as nn
from PIL import Image, ImageOps
from torchvision import models as tvm
from torchvision import transforms as T

from .config import MODEL_DIR

COLOUR = {0: "GREEN", 1: "YELLOW", 2: "ORANGE", 3: "RED"}
UNCERTAINTY_MIN_TOP_PROB = 0.55
UNCERTAINTY_MIN_MARGIN = 0.12


def is_uncertain(top5: list[dict]) -> bool:
    if len(top5) < 2:
        return True
    return (
        top5[0]["prob"] < UNCERTAINTY_MIN_TOP_PROB
        or top5[0]["prob"] - top5[1]["prob"] < UNCERTAINTY_MIN_MARGIN
    )


def _build(name: str, n: int) -> nn.Module:
    fn = getattr(tvm, name)
    m = fn(weights=None)
    if name.startswith(("mobilenet_v3", "efficientnet")):
        m.classifier[-1] = nn.Linear(m.classifier[-1].in_features, n)
    else:
        m.fc = nn.Linear(m.fc.in_features, n)
    return m


def _cam_layer(name: str, m: nn.Module) -> nn.Module:
    return m.layer4[-1] if name.startswith("resnet") else m.features[-1]


class Engine:
    def __init__(self):
        self.meta = json.loads((MODEL_DIR / "model_meta.json").read_text())
        self.classes: list[str] = self.meta["classes"]
        self.class_tier = np.array([max(self.meta["tiers"][c]) for c in self.classes])
        self.thresholds = {int(k): v for k, v in self.meta["thresholds"].items()}
        self.name = self.meta["model"]
        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        self.model = _build(self.name, len(self.classes))
        self.model.load_state_dict(torch.load(MODEL_DIR / "model.pt", map_location="cpu"))
        self.model.eval().to(self.device)
        self.tf = T.Compose([T.Resize((224, 224)), T.ToTensor(), T.Normalize([0.485, 0.456, 0.406], [0.229, 0.224, 0.225])])
        self._acts = self._grads = None
        layer = _cam_layer(self.name, self.model)
        layer.register_forward_hook(lambda m, i, o: setattr(self, "_acts", o))
        layer.register_full_backward_hook(lambda m, gi, go: setattr(self, "_grads", go[0]))
        self._lock = threading.Lock()  # hooks keep state -> serialise requests

    # ------------------------------------------------------------------ decision
    def decide(self, probs: np.ndarray) -> tuple[int, np.ndarray]:
        scores = np.array([probs[self.class_tier == t].sum() for t in range(4)])
        alert = 0
        for t in (1, 2, 3):
            if scores[t] >= self.thresholds[t]:
                alert = t
        return alert, scores

    # ------------------------------------------------------------------ predict
    def predict(self, image_bytes: bytes) -> dict:
        img = ImageOps.exif_transpose(Image.open(io.BytesIO(image_bytes))).convert("RGB")
        x = self.tf(img)[None].to(self.device)
        with self._lock:
            x.requires_grad_(True)
            logits = self.model(x)
            probs = torch.softmax(logits, 1)[0].detach().cpu().numpy()
            alert, scores = self.decide(probs)
            top = int(probs.argmax())
            # explain the species that actually drives the alert (most probable one inside the alerted tier)
            explain_idx = top
            if alert > 0:
                in_tier = np.where(self.class_tier == alert)[0]
                explain_idx = int(in_tier[probs[in_tier].argmax()])
            self.model.zero_grad()
            logits[0, explain_idx].backward()
            w = self._grads.mean(dim=(2, 3), keepdim=True)
            cam = torch.relu((w * self._acts).sum(1))[0].detach().cpu().numpy()
        cam = cv2.resize(cam, (224, 224))
        cam = (cam - cam.min()) / (cam.max() - cam.min() + 1e-8)
        order = np.argsort(-probs)[:5]
        return {
            "image": img,
            "species": self.classes[explain_idx],
            "top1_species": self.classes[top],
            "tier": alert,
            "colour": COLOUR[alert],
            "confidence": float(probs[explain_idx]),
            "tier_scores": {COLOUR[t]: float(scores[t]) for t in range(4)},
            "top5": [{"species": self.classes[i], "prob": float(probs[i])} for i in order],
            "probs": {c: float(p) for c, p in zip(self.classes, probs)},
            "cam": cam,
        }


def box_from_cam(cam: np.ndarray, thresh: float = 0.5):
    ys, xs = np.where(cam >= thresh)
    if len(xs) == 0:
        return None
    h, w = cam.shape
    return [float(xs.min() / w), float(ys.min() / h), float((xs.max() + 1) / w), float((ys.max() + 1) / h)]


def render_heatmap(img: Image.Image, cam: np.ndarray, box, alpha: float = 0.45) -> Image.Image:
    rgb = np.asarray(img.resize((448, int(448 * img.height / img.width))))
    c = cv2.resize(cam, (rgb.shape[1], rgb.shape[0]))
    heat = cv2.cvtColor(cv2.applyColorMap((c * 255).astype(np.uint8), cv2.COLORMAP_JET), cv2.COLOR_BGR2RGB)
    out = (rgb * (1 - alpha) + heat * alpha).astype(np.uint8)
    if box:
        h, w = out.shape[:2]
        cv2.rectangle(out, (int(box[0] * w), int(box[1] * h)), (int(box[2] * w), int(box[3] * h)), (255, 255, 0), 3)
    return Image.fromarray(out)


_engine: Engine | None = None


def get_engine() -> Engine:
    global _engine
    if _engine is None:
        _engine = Engine()
    return _engine
