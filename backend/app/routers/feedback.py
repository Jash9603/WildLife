"""Tap-to-Teach: [Correct] / [Wrong -> pick the right animal]."""
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from .. import config, db, services
from ..inference import get_engine

router = APIRouter(tags=["tap-to-teach"])


class FeedbackIn(BaseModel):
    verdict: Literal["correct", "wrong"]
    corrected_species: str | None = None


def _delete_files(*names):
    for n in names:
        if n:
            (config.UPLOAD_DIR / n).unlink(missing_ok=True)


@router.post("/alerts/{alert_id}/feedback", status_code=201)
def submit_feedback(alert_id: int, f: FeedbackIn):
    e = get_engine()
    if f.corrected_species and f.corrected_species not in e.classes + ["other"]:
        raise HTTPException(422, "unknown species")
    class_tier = {c: max(e.meta["tiers"][c]) for c in e.classes}
    with db.conn() as c:
        a = db.rows(c, "SELECT * FROM alerts WHERE id=?", (alert_id,))
        if not a:
            raise HTTPException(404, "alert not found")
        a = a[0]
        status, reason = services.judge_feedback(a["species"], a["tier"], f.verdict, f.corrected_species, class_tier)
        image_file = a["image_file"]
        if f.corrected_species == "person":
            # Privacy rule from the project plan: never keep pictures of people.
            _delete_files(a["image_file"], a["heatmap_file"])
            c.execute("UPDATE alerts SET image_file=NULL, heatmap_file=NULL WHERE id=?", (alert_id,))
            image_file, reason = None, reason + "; image deleted (person detected)"
        cur = c.execute(
            "INSERT INTO feedback(alert_id,created_at,verdict,corrected_species,status,reason,image_file) VALUES (?,?,?,?,?,?,?)",
            (alert_id, db.now(), f.verdict, f.corrected_species, status, reason, image_file))
        c.execute("UPDATE alerts SET acknowledged_at=COALESCE(acknowledged_at,?) WHERE id=?", (db.now(), alert_id))
        return {"id": cur.lastrowid, "status": status, "reason": reason}


@router.get("/feedback")
def list_feedback(status: str | None = None, limit: int = 200):
    sql = ("SELECT fb.*, a.species AS predicted_species, a.tier AS predicted_tier, a.heatmap_file, fm.name AS farm_name "
           "FROM feedback fb JOIN alerts a ON a.id=fb.alert_id JOIN farms fm ON fm.id=a.farm_id")
    args: list = []
    if status:
        sql += " WHERE fb.status=?"
        args.append(status)
    sql += " ORDER BY fb.id DESC LIMIT ?"
    args.append(min(limit, 1000))
    with db.conn() as c:
        return db.rows(c, sql, args)


class ReviewIn(BaseModel):
    decision: Literal["accept", "reject"]
    final_species: str | None = None


@router.post("/feedback/{fb_id}/review")
def review(fb_id: int, r: ReviewIn):
    """Research-team review for taps that the safety guard held back."""
    with db.conn() as c:
        row = db.rows(c, "SELECT * FROM feedback WHERE id=? AND status='needs_review'", (fb_id,))
        if not row:
            raise HTTPException(404, "no pending feedback with that id")
        status = "accepted" if r.decision == "accept" else "rejected"
        c.execute("UPDATE feedback SET status=?, corrected_species=COALESCE(?,corrected_species), reason=reason||' | reviewed' WHERE id=?",
                  (status, r.final_species, fb_id))
    return {"id": fb_id, "status": status}


@router.get("/feedback/export")
def export_training_set():
    """Accepted taps as (image, label) pairs - consumed by ml/scripts/07_retrain_from_taps.py."""
    with db.conn() as c:
        rows = db.rows(c, "SELECT fb.id, fb.verdict, fb.corrected_species, fb.image_file, a.species AS predicted "
                          "FROM feedback fb JOIN alerts a ON a.id=fb.alert_id WHERE fb.status='accepted' AND fb.image_file IS NOT NULL")
    return [{"id": r["id"], "image_file": r["image_file"],
             "label": r["predicted"] if r["verdict"] == "correct" else r["corrected_species"]}
            for r in rows if (r["predicted"] if r["verdict"] == "correct" else r["corrected_species"]) != "other"]
