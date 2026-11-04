"""Copy the chosen model + its thresholds + the research reports into /backend/models.

The backend never imports from /ml - this folder is the only hand-over point.
Usage: python scripts/06_package_for_backend.py --model mobilenet_v3_large
"""
import argparse
import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src import config as C  # noqa: E402

BACKEND_MODELS = C.ROOT / "backend" / "models"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    a = ap.parse_args()
    BACKEND_MODELS.mkdir(parents=True, exist_ok=True)
    (BACKEND_MODELS / "reports").mkdir(exist_ok=True)

    shutil.copy(C.ARTIFACTS_DIR / "models" / f"{a.model}.pt", BACKEND_MODELS / "model.pt")
    th = json.loads((C.ARTIFACTS_DIR / "thresholds.json").read_text())
    assert th["model"] == a.model, "thresholds.json was tuned for a different model - rerun 04_tune_alerts.py"
    meta = {"model": a.model, "classes": C.CLASSES, "tiers": C.TIERS, "thresholds": th["thresholds"], "img_size": C.IMG_SIZE}
    (BACKEND_MODELS / "model_meta.json").write_text(json.dumps(meta, indent=2))

    for f in ("benchmark.json", "data_report.json", "thresholds.json", "edge_and_explain.json", "tap_to_teach_experiment.json"):
        if (C.ARTIFACTS_DIR / f).exists():
            shutil.copy(C.ARTIFACTS_DIR / f, BACKEND_MODELS / "reports" / f)
    gallery = C.ARTIFACTS_DIR / "gradcam" / "gradcam_gallery.jpg"
    if gallery.exists():
        shutil.copy(gallery, BACKEND_MODELS / "reports" / "gradcam_gallery.jpg")
    print("packaged ->", BACKEND_MODELS)


if __name__ == "__main__":
    main()
