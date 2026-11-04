"""Village Alert Circle: shared messages, manual sightings, weekly hotspot summary."""
from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from PIL import Image
import io

from .. import db, i18n, services

router = APIRouter(tags=["village-circle"])


@router.get("/outbox")
def outbox(farm_id: int | None = None, circle_id: int | None = None, limit: int = 100):
    """Every message the system 'sent' (WhatsApp/Telegram/SMS preview)."""
    sql = ("SELECT o.*, f.name AS farm_name FROM outbox o JOIN farms f ON f.id=o.farm_id WHERE 1=1")
    args: list = []
    if farm_id:
        sql += " AND o.farm_id=?"
        args.append(farm_id)
    if circle_id:
        sql += " AND f.circle_id=?"
        args.append(circle_id)
    sql += " ORDER BY o.id DESC LIMIT ?"
    args.append(min(limit, 500))
    with db.conn() as c:
        return db.rows(c, sql, args)


@router.post("/sightings", status_code=201)
async def post_sighting(farm_id: int = Form(...), species: str = Form(...), note: str = Form(""),
                        image: UploadFile | None = File(None)):
    """A farmer without a camera posts what they saw; it feeds the same map and notifies the circle."""
    with db.conn() as c:
        farm = db.rows(c, "SELECT * FROM farms WHERE id=?", (farm_id,))
        if not farm:
            raise HTTPException(404, "farm not found")
        farm = farm[0]
        if species not in i18n.SPECIES:
            raise HTTPException(422, "unknown species")
        image_file = None
        if image is not None and species != "person":
            image_file = services.save_image(Image.open(io.BytesIO(await image.read())), "sight")
        cur = c.execute("INSERT INTO sightings(farm_id,created_at,species,note,image_file,lat,lon) VALUES (?,?,?,?,?,?,?)",
                        (farm_id, db.now(), species, note, image_file, farm["lat"], farm["lon"]))
        if farm["circle_id"]:
            for n in db.rows(c, "SELECT * FROM farms WHERE circle_id=? AND id!=?", (farm["circle_id"], farm_id)):
                services.queue_message(c, farm=n, alert_id=None, kind="circle", colour="YELLOW",
                                       text=i18n.alert_text("CIRCLE", species, n["language"], farm=farm["name"]), image_file=image_file)
        return {"id": cur.lastrowid}


@router.get("/sightings")
def list_sightings(limit: int = 100):
    with db.conn() as c:
        return db.rows(c, "SELECT s.*, f.name AS farm_name FROM sightings s JOIN farms f ON f.id=s.farm_id ORDER BY s.id DESC LIMIT ?", (limit,))


@router.get("/circles/{circle_id}/summary")
def weekly_summary(circle_id: int, days: int = 7):
    """Which animals, which fields, which hours - the 'weekly hotspot summary' from the project plan."""
    since = f"-{int(days)} days"
    with db.conn() as c:
        by_species = db.rows(c, "SELECT a.species, a.tier, COUNT(*) AS n FROM alerts a JOIN farms f ON f.id=a.farm_id "
                                "WHERE f.circle_id=? AND a.created_at>=datetime('now',?) GROUP BY a.species ORDER BY n DESC", (circle_id, since))
        by_farm = db.rows(c, "SELECT f.id, f.name, f.lat, f.lon, COUNT(a.id) AS n, MAX(a.tier) AS max_tier FROM farms f "
                             "LEFT JOIN alerts a ON a.farm_id=f.id AND a.created_at>=datetime('now',?) WHERE f.circle_id=? GROUP BY f.id", (since, circle_id))
        hours = db.rows(c, "SELECT CAST(strftime('%H', a.created_at) AS INTEGER) AS hour, COUNT(*) AS n FROM alerts a JOIN farms f ON f.id=a.farm_id "
                           "WHERE f.circle_id=? AND a.created_at>=datetime('now',?) GROUP BY hour ORDER BY hour", (circle_id, since))
    peak = max(hours, key=lambda h: h["n"])["hour"] if hours else None
    return {"days": days, "by_species": by_species, "by_farm": by_farm, "by_hour_utc": hours, "peak_hour_utc": peak}
