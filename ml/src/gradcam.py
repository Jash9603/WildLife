"""Step 5: Grad-CAM - which pixels made the model say "leopard"?"""
from __future__ import annotations

import cv2
import numpy as np
import torch


class GradCAM:
    def __init__(self, model: torch.nn.Module, layer: torch.nn.Module):
        self.model, self.acts, self.grads = model.eval(), None, None
        layer.register_forward_hook(lambda m, i, o: setattr(self, "acts", o))
        layer.register_full_backward_hook(lambda m, gi, go: setattr(self, "grads", go[0]))

    def __call__(self, x: torch.Tensor, class_idx: int | None = None):
        """x: (1,3,H,W). Returns (heatmap in [0,1] shape HxW, logits)."""
        x = x.clone().requires_grad_(True)
        logits = self.model(x)
        idx = int(logits.argmax(1)) if class_idx is None else class_idx
        self.model.zero_grad()
        logits[0, idx].backward()
        w = self.grads.mean(dim=(2, 3), keepdim=True)
        cam = torch.relu((w * self.acts).sum(1))[0].detach().cpu().numpy()
        cam = cv2.resize(cam, (x.shape[3], x.shape[2]))
        cam = (cam - cam.min()) / (cam.max() - cam.min() + 1e-8)
        return cam, logits.detach()


def overlay(rgb: np.ndarray, cam: np.ndarray, alpha: float = 0.45) -> np.ndarray:
    cam = cv2.resize(cam, (rgb.shape[1], rgb.shape[0]))
    heat = cv2.cvtColor(cv2.applyColorMap((cam * 255).astype(np.uint8), cv2.COLORMAP_JET), cv2.COLOR_BGR2RGB)
    return (rgb * (1 - alpha) + heat * alpha).astype(np.uint8)


def bbox_from_cam(cam: np.ndarray, thresh: float = 0.5):
    """Tight box (x0,y0,x1,y1) in 0..1 around the hottest region - the 'animal highlighted' box in the alert."""
    ys, xs = np.where(cam >= thresh)
    if len(xs) == 0:
        return None
    h, w = cam.shape
    return xs.min() / w, ys.min() / h, (xs.max() + 1) / w, (ys.max() + 1) / h


def draw_box(rgb: np.ndarray, box, colour=(255, 255, 0)) -> np.ndarray:
    out = rgb.copy()
    if box is None:
        return out
    h, w = out.shape[:2]
    x0, y0, x1, y1 = int(box[0] * w), int(box[1] * h), int(box[2] * w), int(box[3] * h)
    cv2.rectangle(out, (x0, y0), (x1, y1), colour, max(2, w // 120))
    return out
