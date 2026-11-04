"""Clean the raw album, remove duplicates, split FIRST, then augment only the training split.

Order matters (see decisions.md D-04..D-09):
  1. collect images from the folders we trust (leftover *output* folders are ignored)
  2. drop unreadable / tiny files
  3. find exact + near duplicates with perceptual hashes -> keep one, drop conflicting-label clusters
  4. cap very large classes
  5. stratified train / val / test split
  6. write resized images + manifest
  7. augment TRAIN only for small classes (flip/rotate/colour + field degradations)
  8. build "field-condition" copies of val and test (night, IR, blur, fog, rain, low-res)
"""
from __future__ import annotations

import json
import random
import shutil
import sys
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2
import imagehash
import numpy as np
import pandas as pd
from PIL import Image, ImageOps
from tqdm import tqdm

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src import config as C  # noqa: E402
from src.degrade import DEGRADATIONS, degrade_with, random_degrade  # noqa: E402

Image.MAX_IMAGE_PIXELS = None
MIN_SIDE = 64
STORE_SHORT_SIDE = 256
EXTS = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}


# ------------------------------------------------------------------ 1. collect
def collect() -> list[dict]:
    rows = []
    for folder, cls in C.FOLDER_TO_CLASS.items():
        d = C.RAW_DIR / folder
        for p in sorted(d.iterdir()):
            if p.suffix.lower() in EXTS:
                rows.append({"path": p, "cls": cls, "source": f"album:{folder}"})
    for cls in ("person", "nothing", "bear"):
        d = C.EXTERNAL_DIR / cls
        if d.exists():
            for p in sorted(d.glob("*.jpg")):
                rows.append({"path": p, "cls": cls, "source": f"coco:{cls}"})
    return rows


# ------------------------------------------------------------------ 2+3. load & hash
def load_and_hash(row: dict):
    try:
        with Image.open(row["path"]) as im:
            im = ImageOps.exif_transpose(im).convert("RGB")
            w, h = im.size
            if min(w, h) < MIN_SIDE:
                return row, "tiny", None
            ph = imagehash.phash(im, hash_size=8)
            dh = imagehash.dhash(im, hash_size=8)
            ah = imagehash.average_hash(im, hash_size=8)
            return row, "ok", (int(str(ph), 16), int(str(dh), 16), int(str(ah), 16), w * h)
    except Exception:  # noqa: BLE001
        return row, "corrupt", None


_POP = np.array([bin(i).count("1") for i in range(256)], dtype=np.uint8)


def popcount64(x: np.ndarray) -> np.ndarray:
    return _POP[x.view(np.uint8).reshape(*x.shape, 8)].sum(-1)


def near_duplicate_clusters(hashes: np.ndarray) -> list[int]:
    """Union-find over pairs whose phash AND dhash are both very close."""
    n = len(hashes)
    parent = list(range(n))

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    ph, dh = hashes[:, 0], hashes[:, 1]
    for start in tqdm(range(0, n, 1000), desc="dup-scan"):
        sl = slice(start, min(n, start + 1000))
        dp = popcount64(ph[sl, None] ^ ph[None, :])
        cand = np.argwhere(dp <= 5)
        for i, j in cand:
            gi = start + i
            if gi < j and popcount64(np.array([dh[gi] ^ dh[j]], dtype=np.uint64))[0] <= 8:
                a, b = find(gi), find(int(j))
                if a != b:
                    parent[a] = b
    return [find(i) for i in range(n)]


# ------------------------------------------------------------------ 6. save
def read_rgb(path: Path) -> np.ndarray:
    with Image.open(path) as im:
        im = ImageOps.exif_transpose(im).convert("RGB")
        w, h = im.size
        s = STORE_SHORT_SIDE / min(w, h)
        if s < 1:
            im = im.resize((round(w * s), round(h * s)), Image.LANCZOS)
        return np.asarray(im)


def save_jpg(arr: np.ndarray, out: Path):
    out.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(arr).save(out, quality=92)


# ------------------------------------------------------------------ 7. augment
def geometric_colour_aug(img: np.ndarray, rng: random.Random) -> np.ndarray:
    h, w = img.shape[:2]
    if rng.random() < 0.5:
        img = img[:, ::-1]
    ang, sc = rng.uniform(-15, 15), rng.uniform(0.85, 1.25)
    M = cv2.getRotationMatrix2D((w / 2, h / 2), ang, sc)
    img = cv2.warpAffine(np.ascontiguousarray(img), M, (w, h), borderMode=cv2.BORDER_REFLECT)
    hsv = cv2.cvtColor(img, cv2.COLOR_RGB2HSV).astype(np.float32)
    hsv[..., 1] *= rng.uniform(0.7, 1.3)
    hsv[..., 2] *= rng.uniform(0.7, 1.3)
    return cv2.cvtColor(np.clip(hsv, 0, 255).astype(np.uint8), cv2.COLOR_HSV2RGB)


def main():
    rng = random.Random(C.SEED)
    report: dict = {}

    rows = collect()
    report["collected"] = dict(Counter(r["cls"] for r in rows))
    print(f"collected {len(rows)} files")

    # ---- load/hash
    with ThreadPoolExecutor(8) as ex:
        results = list(tqdm(ex.map(load_and_hash, rows), total=len(rows), desc="hash"))
    bad = Counter(status for _, status, _ in results if status != "ok")
    good = [(r, h) for r, s, h in results if s == "ok"]
    report["unreadable_or_tiny"] = dict(bad)
    hashes = np.array([[h[0], h[1], h[2], h[3]] for _, h in good], dtype=np.uint64)
    labels = [r["cls"] for r, _ in good]

    # ---- duplicates
    cluster = near_duplicate_clusters(hashes)
    members = defaultdict(list)
    for i, c in enumerate(cluster):
        members[c].append(i)
    keep, dropped_dup, dropped_conflict = [], Counter(), Counter()
    for idxs in members.values():
        classes = {labels[i] for i in idxs}
        if len(classes) > 1:  # same picture filed under two classes -> label is unreliable
            for i in idxs:
                dropped_conflict[labels[i]] += 1
            continue
        best = max(idxs, key=lambda i: hashes[i][3])  # keep the highest resolution copy
        keep.append(best)
        for i in idxs:
            if i != best:
                dropped_dup[labels[i]] += 1
    report["duplicates_removed"] = dict(dropped_dup)
    report["label_conflicts_removed"] = dict(dropped_conflict)
    report["after_dedup"] = dict(Counter(labels[i] for i in keep))

    # ---- cap
    by_cls = defaultdict(list)
    for i in keep:
        by_cls[labels[i]].append(i)
    for cls, idxs in by_cls.items():
        rng.shuffle(idxs)
        by_cls[cls] = idxs[: C.MAX_PER_CLASS_TOTAL]
    report["after_cap"] = {c: len(v) for c, v in by_cls.items()}

    # ---- split (stratified)
    out_root = C.PROCESSED_DIR
    if out_root.exists():
        shutil.rmtree(out_root)
    manifest = []
    for cls, idxs in tqdm(by_cls.items(), desc="split+save"):
        n = len(idxs)
        frac = C.SPLIT_SMALL if n < C.SMALL_CLASS_N else C.SPLIT  # small classes: bigger val/test so scores mean something
        n_val, n_test = max(1, round(n * frac[1])), max(1, round(n * frac[2]))
        parts = {"test": idxs[:n_test], "val": idxs[n_test:n_test + n_val], "train": idxs[n_test + n_val:]}
        for split, ids in parts.items():
            for k, i in enumerate(ids):
                row = good[i][0]
                arr = read_rgb(row["path"])
                rel = f"{split}/{cls}/{cls}_{k:04d}.jpg"
                save_jpg(arr, out_root / rel)
                manifest.append({"file": rel, "split": split, "cls": cls, "source": row["source"], "synthetic": False})
    report["split_counts"] = {s: dict(Counter(m["cls"] for m in manifest if m["split"] == s)) for s in ("train", "val", "test")}

    # ---- augment train for minority classes
    train_counts = Counter(m["cls"] for m in manifest if m["split"] == "train")
    originals = defaultdict(list)
    for m in manifest:
        if m["split"] == "train":
            originals[m["cls"]].append(m["file"])
    aug_added = {}
    for cls, n in train_counts.items():
        need = C.TARGET_PER_CLASS_TRAIN - n
        if need <= 0:
            continue
        for k in range(need):
            src = rng.choice(originals[cls])
            img = geometric_colour_aug(np.asarray(Image.open(out_root / src).convert("RGB")), rng)
            if rng.random() < 0.5:
                img = random_degrade(img, rng)
            rel = f"train/{cls}/{cls}_aug{k:04d}.jpg"
            save_jpg(img, out_root / rel)
            manifest.append({"file": rel, "split": "train", "cls": cls, "source": "augmented:" + src, "synthetic": True})
        aug_added[cls] = need
    report["augmented_added"] = aug_added

    # ---- field-condition copies of val and test
    names = list(DEGRADATIONS)
    for split in ("val", "test"):
        files = [m for m in manifest if m["split"] == split]
        for k, m in enumerate(tqdm(files, desc=f"{split}_field")):
            img = np.asarray(Image.open(out_root / m["file"]).convert("RGB"))
            deg = degrade_with(names[k % len(names)], img, seed=C.SEED + k)
            rel = m["file"].replace(f"{split}/", f"{split}_field/", 1)
            save_jpg(deg, out_root / rel)
            manifest.append({"file": rel, "split": f"{split}_field", "cls": m["cls"],
                             "source": f"degraded:{names[k % len(names)]}", "synthetic": True})

    pd.DataFrame(manifest).to_csv(out_root / "manifest.csv", index=False)
    report["final_train"] = dict(Counter(m["cls"] for m in manifest if m["split"] == "train"))
    C.ARTIFACTS_DIR.mkdir(exist_ok=True)
    (C.ARTIFACTS_DIR / "data_report.json").write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
