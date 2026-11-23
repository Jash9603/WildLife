import os
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parents[1]
load_dotenv(BACKEND_DIR / ".env")  # real environment variables still win over the file
MODEL_DIR = Path(os.getenv("WILDGUARD_MODEL_DIR", BACKEND_DIR / "models"))
DATA_DIR = Path(os.getenv("WILDGUARD_DATA_DIR", BACKEND_DIR / "data"))
UPLOAD_DIR = DATA_DIR / "uploads"
DB_PATH = DATA_DIR / "wildguard.db"

# Optional real messaging. Without these the system still works: messages land in the
# "outbox" table and the dashboard shows them as a phone-style preview.
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
STORE_IMAGES = os.getenv("WILDGUARD_STORE_IMAGES", "false").strip().lower() in {"1", "true", "yes", "on"}
IMAGE_RETENTION_DAYS = int(os.getenv("WILDGUARD_IMAGE_RETENTION_DAYS", "30"))
if IMAGE_RETENTION_DAYS < 1:
    raise ValueError("WILDGUARD_IMAGE_RETENTION_DAYS must be at least 1")

# Alerts for the same farm + same tier within this window are merged (stops 40 pings for one animal).
COOLDOWN_SECONDS = int(os.getenv("WILDGUARD_COOLDOWN_SECONDS", "0"))  # 0 = off by default for demos
CORS_ORIGINS = os.getenv("WILDGUARD_CORS", "http://localhost:5173,http://127.0.0.1:5173").split(",")

for d in (DATA_DIR, UPLOAD_DIR):
    d.mkdir(parents=True, exist_ok=True)
