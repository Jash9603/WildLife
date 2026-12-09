from fastapi import APIRouter, File, Form, UploadFile

from .. import db, deterrents, i18n, services
from ..inference import box_from_cam, get_engine, is_uncertain
from ..uploads import read_image_upload
from .farms import get_farm

router = APIRouter(tags=["predict"])


@router.post("/predict")
async def predict(image: UploadFile = File(...), farm_id: int = Form(...), raise_alert: bool = Form(True)):
    """Camera/dashboard uploads a frame -> species, tier, colour, Grad-CAM box, and (if not GREEN) an alert."""
    data, _ = await read_image_upload(image)
    pred = get_engine().predict(data)
    pred["uncertain"] = is_uncertain(pred["top5"])

    with db.conn() as c:
        farm = get_farm(c, farm_id)
        if raise_alert:
            c.execute("BEGIN IMMEDIATE")
        alert = services.raise_alert(c, farm, pred) if raise_alert else None
        deterrent = deterrents.recommend(c, farm_id, pred, record=raise_alert)
    box = box_from_cam(pred["cam"])
    lang = farm["language"]
    return {
        "species": pred["species"],
        "species_local": i18n.species_name(pred["species"], lang),
        "top1_species": pred["top1_species"],
        "tier": pred["tier"],
        "colour": pred["colour"],
        "confidence": pred["confidence"],
        "uncertain": pred["uncertain"],
        "uncertainty_reason": "Low confidence or close competing predictions; verify before acting." if pred["uncertain"] else None,
        "tier_scores": pred["tier_scores"],
        "top5": pred["top5"],
        "box": box,
        "response": i18n.RESPONSE_EN[pred["colour"]],
        "message": i18n.alert_text(pred["colour"], pred["species"], lang) if pred["tier"] else None,
        "alert": alert,
        "deterrent": deterrent,
    }
