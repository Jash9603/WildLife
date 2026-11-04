"""Download the classes the album is missing (person, empty scenes) plus extra bear photos.

Source: COCO val2017 (open licence for research use). We only download the annotation file
and then the individual images we need - not the full 6 GB image set.

Output: data/external/{person,nothing,bear}/*.jpg
"""
import json
import random
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx
from remotezip import RemoteZip

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.config import EXTERNAL_DIR, SEED  # noqa: E402

ANN_URL = "http://images.cocodataset.org/annotations/annotations_trainval2017.zip"
IMG_URL = "http://images.cocodataset.org/val2017/{:012d}.jpg"
N_PERSON, N_NOTHING = 500, 500

ANIMAL_NAMES = {"bird", "cat", "dog", "horse", "sheep", "cow", "elephant", "bear", "zebra", "giraffe", "teddy bear"}
# Scenes with these objects are "outdoor/empty-ish": nothing living, nothing indoors-dominant.
OUTDOOR_OK = {"traffic light", "fire hydrant", "stop sign", "bench", "parking meter", "kite", "truck", "car", "boat", "bus", "train"}


def load_annotations() -> dict:
    cache = EXTERNAL_DIR / "_instances_val2017.json"
    if cache.exists():
        return json.loads(cache.read_text())
    print("Fetching only instances_val2017.json (~6 MB) out of the 250 MB zip via HTTP range requests ...")
    with RemoteZip(ANN_URL) as z:
        data = z.read("annotations/instances_val2017.json")
    cache.write_bytes(data)
    return json.loads(data)


def download(job):
    img_id, dest = job
    if dest.exists():
        return True
    try:
        r = httpx.get(IMG_URL.format(img_id), timeout=60)
        r.raise_for_status()
        dest.write_bytes(r.content)
        return True
    except Exception as e:  # noqa: BLE001
        print("fail", img_id, e)
        return False


def main():
    EXTERNAL_DIR.mkdir(parents=True, exist_ok=True)
    rng = random.Random(SEED)
    coco = load_annotations()
    cat_name = {c["id"]: c["name"] for c in coco["categories"]}
    per_img: dict[int, set] = {}
    for a in coco["annotations"]:
        per_img.setdefault(a["image_id"], set()).add(cat_name[a["category_id"]])

    person_only = [i for i, s in per_img.items() if "person" in s and not (s & ANIMAL_NAMES)]
    bears = [i for i, s in per_img.items() if "bear" in s and "person" not in s]
    # "nothing": has objects (so it is a real scene) but no person and no animal at all
    nothing = [i for i, s in per_img.items() if not (s & ANIMAL_NAMES) and "person" not in s and (s & OUTDOOR_OK)]
    rng.shuffle(person_only)
    rng.shuffle(nothing)
    print(f"candidates person={len(person_only)} bear={len(bears)} nothing={len(nothing)}")

    jobs = []
    for name, ids in (("person", person_only[:N_PERSON]), ("nothing", nothing[:N_NOTHING]), ("bear", bears)):
        d = EXTERNAL_DIR / name
        d.mkdir(exist_ok=True)
        jobs += [(i, d / f"coco_{i}.jpg") for i in ids]
    with ThreadPoolExecutor(16) as ex:
        ok = sum(ex.map(download, jobs))
    print(f"downloaded {ok}/{len(jobs)}")


if __name__ == "__main__":
    main()
