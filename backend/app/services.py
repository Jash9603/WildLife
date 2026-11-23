"""Business rules: raising alerts, messaging, Village Alert Circle fan-out, Tap-to-Teach safety guard."""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

import httpx
from PIL import Image

from . import config, db, i18n
from .inference import box_from_cam, render_heatmap

TIER_OF_COLOUR = {"GREEN": 0, "YELLOW": 1, "ORANGE": 2, "RED": 3}


# ------------------------------------------------------------------ messaging
def _telegram_send(chat_id: str, text: str, photo_path: str | None) -> tuple[bool, str | None]:
    if not (config.TELEGRAM_BOT_TOKEN and chat_id):
        return False, "Telegram is not configured for this farm"
    base = f"https://api.telegram.org/bot{config.TELEGRAM_BOT_TOKEN}"
    markup = '{"inline_keyboard":[[{"text":"✅ Correct","callback_data":"ok"},{"text":"❌ Wrong","callback_data":"wrong"}]]}'
    try:
        if photo_path:
            with open(photo_path, "rb") as f:
                r = httpx.post(f"{base}/sendPhoto", data={"chat_id": chat_id, "caption": text, "reply_markup": markup},
                               files={"photo": f}, timeout=15)
        else:
            r = httpx.post(f"{base}/sendMessage", data={"chat_id": chat_id, "text": text}, timeout=15)
        if r.is_success:
            return True, None
        return False, f"Telegram returned HTTP {r.status_code}"
    except httpx.HTTPError as exc:
        return False, f"Telegram request failed ({type(exc).__name__})"


def queue_message(c, *, farm: dict, alert_id: int, kind: str, colour: str, text: str, image_file: str | None):
    chat_id = farm.get("telegram_chat_id") or ""
    configured = bool(config.TELEGRAM_BOT_TOKEN and chat_id)
    delivered, error = _telegram_send(
        chat_id, text, str(config.UPLOAD_DIR / image_file) if image_file else None
    ) if configured else (False, None)
    c.execute(
        "INSERT INTO outbox(created_at,farm_id,alert_id,kind,language,colour,text,image_file,delivered,channel,attempts,last_error) "
        "VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
        (db.now(), farm["id"], alert_id, kind, farm["language"], colour, text, image_file, int(delivered),
         "telegram" if delivered else ("telegram_failed" if configured else "simulated"),
         int(configured), error),
    )


def retry_outbox(c, message: dict, farm: dict) -> dict:
    chat_id = farm.get("telegram_chat_id") or ""
    delivered, error = _telegram_send(
        chat_id,
        message["text"],
        str(config.UPLOAD_DIR / message["image_file"]) if message.get("image_file") else None,
    )
    attempts = message.get("attempts", 0) + 1
    channel = "telegram" if delivered else "telegram_failed"
    c.execute(
        "UPDATE outbox SET delivered=?,channel=?,attempts=?,last_error=? WHERE id=?",
        (int(delivered), channel, attempts, error, message["id"]),
    )
    return {"id": message["id"], "delivered": delivered, "channel": channel, "attempts": attempts, "error": error}


# ------------------------------------------------------------------ alerts
def save_image(img: Image.Image, prefix: str) -> str:
    name = f"{prefix}_{uuid.uuid4().hex[:12]}.jpg"
    img.convert("RGB").save(config.UPLOAD_DIR / name, quality=88)
    return name


def in_cooldown(c, farm_id: int, tier: int) -> bool:
    if config.COOLDOWN_SECONDS <= 0:
        return False
    since = (datetime.now(timezone.utc) - timedelta(seconds=config.COOLDOWN_SECONDS)).isoformat(timespec="seconds")
    return c.execute("SELECT 1 FROM alerts WHERE farm_id=? AND tier>=? AND created_at>=? LIMIT 1", (farm_id, tier, since)).fetchone() is not None


def raise_alert(c, farm: dict, pred: dict, source: str = "camera") -> dict | None:
    """Create the alert row + messages. Returns None for GREEN/silent or when merged by cooldown.

    Privacy: images that look like a person are never written to disk.
    """
    tier, species = pred["tier"], pred["species"]
    if tier == 0:
        return None
    if in_cooldown(c, farm["id"], tier):
        return None
    lang = farm["language"]
    box = box_from_cam(pred["cam"])
    store_image = config.STORE_IMAGES and bool(farm.get("image_consent", 0))
    image_file = save_image(pred["image"], "cap") if store_image else None
    heat_file = save_image(render_heatmap(pred["image"], pred["cam"], box), "heat") if store_image else None
    text = i18n.alert_text(pred["colour"], species, lang)
    cur = c.execute(
        "INSERT INTO alerts(farm_id,created_at,species,tier,colour,confidence,probs,image_file,heatmap_file,box,message,language,source,uncertain) "
        "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (farm["id"], db.now(), species, tier, pred["colour"], pred["confidence"], db.dumps(pred["probs"]),
         image_file, heat_file, db.dumps(box), text, lang, source, int(pred.get("uncertain", False))),
    )
    alert_id = cur.lastrowid
    queue_message(c, farm=farm, alert_id=alert_id, kind="alert", colour=pred["colour"], text=text, image_file=heat_file)
    if tier == 3 and farm.get("circle_id"):
        share_with_circle(c, farm, alert_id, species, heat_file)
    return {"id": alert_id, "message": text, "heatmap_file": heat_file, "image_file": image_file, "box": box}


def share_with_circle(c, farm: dict, alert_id: int, species: str, image_file: str | None):
    """RED alerts reach every neighbour in the circle, even if their own camera saw nothing."""
    for n in db.rows(c, "SELECT * FROM farms WHERE circle_id=? AND id!=?", (farm["circle_id"], farm["id"])):
        text = i18n.alert_text("CIRCLE", species, n["language"], farm=farm["name"])
        queue_message(c, farm=n, alert_id=alert_id, kind="circle", colour="RED", text=text, image_file=image_file)


# ------------------------------------------------------------------ Tap-to-Teach
def judge_feedback(predicted_species: str, predicted_tier: int, verdict: str, corrected: str | None,
                   class_tier: dict[str, int]) -> tuple[str, str]:
    """Return (status, reason). Implements the 'never soften a Tier 3 alarm on one tap' guard."""
    if verdict == "correct":
        return "accepted", "farmer confirmed the label"
    if not corrected:
        return "needs_review", "marked wrong without choosing the right animal"
    if corrected == "other":
        return "needs_review", "possible species not in the album - flagged for the research team"
    if predicted_tier == 3 and class_tier.get(corrected, 0) < 3:
        return "needs_review", "a single tap cannot lower a Tier 3 (RED) alarm - held for expert review"
    return "accepted", "farmer corrected the label"
