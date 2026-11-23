import json

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from .. import config, i18n
from ..inference import get_engine

router = APIRouter(tags=["meta"])


@router.get("/health")
def health():
    try:
        e = get_engine()
        return {"status": "ok", "model": e.name, "device": e.device}
    except FileNotFoundError:
        return {"status": "no_model"}


@router.get("/meta")
def meta():
    e = get_engine()
    return {
        "classes": e.classes,
        "tiers": e.meta["tiers"],
        "thresholds": e.thresholds,
        "model": e.name,
        "languages": i18n.LANGUAGES,
        "voice_locale": i18n.VOICE_LOCALE,
        "species_names": i18n.SPECIES,
        "response_en": i18n.RESPONSE_EN,
        "image_storage_enabled": config.STORE_IMAGES,
        "live_telegram_enabled": bool(config.TELEGRAM_BOT_TOKEN),
        "sms_enabled": False,
        "whatsapp_enabled": False,
    }


@router.get("/reports/gradcam")
def gradcam_gallery():
    p = config.MODEL_DIR / "reports" / "gradcam_gallery.jpg"
    if not p.exists():
        raise HTTPException(404, "no gallery")
    return FileResponse(p)


@router.get("/reports")
def reports():
    """Research artefacts produced by the ML pipeline (benchmark, data audit, thresholds, edge export)."""
    out = {}
    for f in (config.MODEL_DIR / "reports").glob("*.json"):
        out[f.stem] = json.loads(f.read_text())
    return out
