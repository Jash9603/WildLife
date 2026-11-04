"""Steps 4 + 5 for the chosen model.

Step 4 (edge): export ONNX, make an INT8-quantised copy, compare size / speed / accuracy.
Step 5 (explain): Grad-CAM gallery + a "does the model look at the animal?" sanity score.

Usage: python scripts/05_explain_and_export.py --model mobilenet_v3_large
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
import onnxruntime as ort
import torch
from PIL import Image
from onnxruntime.quantization import QuantType, quantize_dynamic

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src import config as C  # noqa: E402
from src.data import WildlifeDataset, eval_tf  # noqa: E402
from src.gradcam import GradCAM, overlay  # noqa: E402
from src.models import build, gradcam_target_layer  # noqa: E402


def export(model_name: str, model) -> dict:
    d = C.ARTIFACTS_DIR / "edge"
    d.mkdir(exist_ok=True)
    fp32, int8 = d / f"{model_name}.onnx", d / f"{model_name}_int8.onnx"
    model = model.eval().cpu()
    torch.onnx.export(model, torch.randn(1, 3, 224, 224), str(fp32), input_names=["image"], output_names=["logits"],
                      opset_version=17, dynamo=False)
    quantize_dynamic(str(fp32), str(int8), weight_type=QuantType.QUInt8)

    ds = WildlifeDataset("test_field", eval_tf())
    idx = np.random.default_rng(0).choice(len(ds), min(400, len(ds)), replace=False)
    out = {}
    for tag, path in (("fp32", fp32), ("int8", int8)):
        sess = ort.InferenceSession(str(path), providers=["CPUExecutionProvider"])
        correct, t = 0, 0.0
        for i in idx:
            x, y = ds[int(i)]
            t0 = time.perf_counter()
            lg = sess.run(None, {"image": x.numpy()[None]})[0]
            t += time.perf_counter() - t0
            correct += int(lg.argmax() == y)
        out[tag] = {"size_mb": round(path.stat().st_size / 1e6, 2), "ms_per_image_cpu": round(t / len(idx) * 1000, 1),
                    "field_test_accuracy_400_sample": round(correct / len(idx), 4)}
    return out


def explain(model_name: str, model, n_per_class: int = 2) -> dict:
    out_dir = C.ARTIFACTS_DIR / "gradcam"
    out_dir.mkdir(exist_ok=True)
    cam = GradCAM(model.cpu(), gradcam_target_layer(model_name, model))
    ds = WildlifeDataset("test", eval_tf())
    tf = eval_tf()
    centre_mass, rows = [], []
    for ci, cls in enumerate(C.CLASSES):
        picks = [i for i in range(len(ds)) if ds.df.cls[i] == cls][:n_per_class]
        for i in picks:
            img = Image.open(C.PROCESSED_DIR / ds.df.file[i]).convert("RGB").resize((224, 224))
            heat, logits = cam(tf(img)[None], ci)
            tile = overlay(np.asarray(img), heat)
            rows.append(np.concatenate([np.asarray(img), tile], 1))
            # fraction of heat energy inside the central 60% box: low => model may be looking at background
            c = heat[45:179, 45:179].sum() / (heat.sum() + 1e-8)
            centre_mass.append((cls, float(c)))
    grid_cols = 3
    tiles = [np.concatenate(rows[i:i + grid_cols], 1) for i in range(0, len(rows) - grid_cols + 1, grid_cols)]
    Image.fromarray(np.concatenate(tiles, 0)).save(out_dir / "gradcam_gallery.jpg", quality=85)
    per = {}
    for cls, v in centre_mass:
        per.setdefault(cls, []).append(v)
    return {c: round(float(np.mean(v)), 3) for c, v in per.items()}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    a = ap.parse_args()
    model = build(a.model, pretrained=False)
    model.load_state_dict(torch.load(C.ARTIFACTS_DIR / "models" / f"{a.model}.pt", map_location="cpu"))
    report = {"model": a.model, "edge": export(a.model, model), "gradcam_centre_mass": explain(a.model, model)}
    (C.ARTIFACTS_DIR / "edge_and_explain.json").write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
