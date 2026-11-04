from fastapi import APIRouter, File, Form, HTTPException, UploadFile

from .. import db, i18n, services
from ..inference import box_from_cam, get_engine
from .farms import get_farm

router = APIRouter(tags=["predict"])
MAX_BYTES = 10 * 1024 * 1024


@router.post("/predict")
async def predict(image: UploadFile = File(...), farm_id: int = Form(...), raise_alert: bool = Form(True)):
    """Camera/dashboard uploads a frame -> species, tier, colour, Grad-CAM box, and (if not GREEN) an alert."""
    data = await image.read()
    if len(data) > MAX_BYTES:
        raise HTTPException(413, "image too large (max 10 MB)")
    try:
        pred = get_engine().predict(data)
    except Exception as exc:  # noqa: BLE001 - PIL raises many types for bad files
        raise HTTPException(400, f"could not read image: {exc}") from exc

    with db.conn() as c:
        farm = get_farm(c, farm_id)
        alert = services.raise_alert(c, farm, pred) if raise_alert else None
    box = box_from_cam(pred["cam"])
    lang = farm["language"]
    return {
        "species": pred["species"],
        "species_local": i18n.species_name(pred["species"], lang),
        "top1_species": pred["top1_species"],
        "tier": pred["tier"],
        "colour": pred["colour"],
        "confidence": pred["confidence"],
        "tier_scores": pred["tier_scores"],
        "top5": pred["top5"],
        "box": box,
        "response": i18n.RESPONSE_EN[pred["colour"]],
        "message": i18n.alert_text(pred["colour"], pred["species"], lang) if pred["tier"] else None,
        "alert": alert,
    }
