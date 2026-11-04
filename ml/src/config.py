"""Single source of truth for paths, class list, threat tiers and thresholds."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = ROOT / "ANIMALS" / "Animals"
EXTERNAL_DIR = ROOT / "data" / "external"
PROCESSED_DIR = ROOT / "data" / "processed"          # clean + split (train/val/test)
ARTIFACTS_DIR = ROOT / "artifacts"                   # trained models, reports, plots
SEED = 42
IMG_SIZE = 224

# ---------------------------------------------------------------- raw folder -> class
# Several raw folders can feed one class. Output-of-augmentation folders are deliberately absent.
FOLDER_TO_CLASS = {
    "deer": "deer",
    "bison": "bison",
    "Boar & pig": "boar_pig",
    "Fox & wolf": "fox_wolf",
    "grizzly bear": "bear",
    "hare": "hare",
    "porcupine": "porcupine",
    "Rodents & Rats": "rodent",
    "raw-img/sqril": "rodent",          # squirrels are rodents -> crop raiders
    "snakes": "snake",
    "new": "snake",                     # 4 extra snake photos
    "Tiger & Leopad": "big_cat",
    "Birds": "bird",
    "raw-img/hen": "bird",
    "raw-img/Elephant": "elephant",
    "raw-img/Cow": "livestock",
    "raw-img/sheep": "livestock",
    "raw-img/dog": "dog",
    "raw-img/cat": "house_cat",
}
IGNORED_FOLDERS = ["bision output", "bison output", ".ipynb_checkpoints"]  # pre-augmented leftovers

CLASSES = [
    "bear", "big_cat", "bird", "bison", "boar_pig", "deer", "dog", "elephant", "fox_wolf",
    "hare", "house_cat", "livestock", "nothing", "person", "porcupine", "rodent", "snake",
]

# ---------------------------------------------------------------- threat tiers
# tiers a class belongs to (an animal may be in several; the most serious wins)
TIERS = {
    "deer": [1], "boar_pig": [1], "hare": [1], "rodent": [1], "porcupine": [1],
    "fox_wolf": [2], "big_cat": [2, 3], "bear": [2, 3],
    "snake": [3], "bison": [3], "elephant": [3],
    "bird": [0], "dog": [0], "house_cat": [0], "livestock": [0], "nothing": [0], "person": [0],
}
TIER_COLOUR = {0: "GREEN", 1: "YELLOW", 2: "ORANGE", 3: "RED"}


def tier_of(cls: str) -> int:
    return max(TIERS[cls])


# Decision thresholds on the *summed probability of a tier* (tuned in 05_tune_thresholds).
DEFAULT_TIER_THRESHOLDS = {3: 0.30, 2: 0.45, 1: 0.60}

TARGET_PER_CLASS_TRAIN = 600     # classes above this are down-sampled, below are augmented up to it
MAX_PER_CLASS_TOTAL = 1500       # hard cap per class after dedup (stops dog/cat dominating)
SPLIT = (0.70, 0.15, 0.15)
SPLIT_SMALL = (0.60, 0.20, 0.20)   # for classes with < SMALL_CLASS_N images after de-duplication
SMALL_CLASS_N = 150
