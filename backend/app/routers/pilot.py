"""Local pilot operations: simulated device heartbeats, consent, and observed activity."""
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from .. import config, db

router = APIRouter(tags=["pilot-operations"])


class Heartbeat(BaseModel):
    battery_percent: float = Field(ge=0, le=100)
    signal_percent: float = Field(ge=0, le=100)


class ImageConsent(BaseModel):
    enabled: bool


def _delete_farm_images(c, farm_id: int) -> None:
    alert_rows = db.rows(
        c, "SELECT id,image_file,heatmap_file FROM alerts WHERE farm_id=?", (farm_id,)
    )
    alert_ids = [row["id"] for row in alert_rows]
    names = {
        name
        for row in alert_rows
        for name in (row["image_file"], row["heatmap_file"])
        if name
    }
    names.update(
        row["image_file"]
        for row in db.rows(c, "SELECT image_file FROM sightings WHERE farm_id=?", (farm_id,))
        if row["image_file"]
    )
    if alert_ids:
        placeholders = ",".join("?" for _ in alert_ids)
        names.update(
            row["image_file"]
            for row in db.rows(
                c, f"SELECT image_file FROM feedback WHERE alert_id IN ({placeholders})", alert_ids
            )
            if row["image_file"]
        )
        names.update(
            row["image_file"]
            for row in db.rows(
                c, f"SELECT image_file FROM outbox WHERE alert_id IN ({placeholders})", alert_ids
            )
            if row["image_file"]
        )
    if names:
        for name in names:
            path = (config.UPLOAD_DIR / name).resolve()
            if path.parent != config.UPLOAD_DIR.resolve():
                raise ValueError("stored media path is outside the upload directory")
            if path.exists():
                path.unlink()
        placeholders = ",".join("?" for _ in names)
        values = tuple(names)
        c.execute(f"UPDATE alerts SET image_file=NULL WHERE farm_id=? AND image_file IN ({placeholders})", (farm_id, *values))
        c.execute(f"UPDATE alerts SET heatmap_file=NULL WHERE farm_id=? AND heatmap_file IN ({placeholders})", (farm_id, *values))
        if alert_ids:
            alert_placeholders = ",".join("?" for _ in alert_ids)
            c.execute(
                f"UPDATE feedback SET image_file=NULL WHERE alert_id IN ({alert_placeholders})",
                alert_ids,
            )
        c.execute(f"UPDATE sightings SET image_file=NULL WHERE farm_id=? AND image_file IN ({placeholders})", (farm_id, *values))
        c.execute(f"UPDATE outbox SET image_file=NULL WHERE image_file IN ({placeholders})", values)


@router.get("/devices")
def list_devices():
    with db.conn() as c:
        devices = db.rows(
            c,
            "SELECT d.*, f.name AS farm_name FROM devices d JOIN farms f ON f.id=d.farm_id ORDER BY d.id",
        )
    now = datetime.now(timezone.utc)
    for device in devices:
        last_seen = datetime.fromisoformat(device["last_seen"]) if device["last_seen"] else None
        if last_seen and last_seen.tzinfo is None:
            last_seen = last_seen.replace(tzinfo=timezone.utc)
        device["status"] = "online" if last_seen and now - last_seen <= timedelta(minutes=10) else "offline"
    return devices


@router.post("/devices/{device_id}/heartbeat")
def heartbeat(device_id: int, payload: Heartbeat):
    with db.conn() as c:
        cur = c.execute(
            "UPDATE devices SET last_seen=?,battery_percent=?,signal_percent=? WHERE id=?",
            (db.now(), payload.battery_percent, payload.signal_percent, device_id),
        )
        if cur.rowcount == 0:
            raise HTTPException(404, "device not found")
        return db.rows(c, "SELECT * FROM devices WHERE id=?", (device_id,))[0]


@router.put("/farms/{farm_id}/image-consent")
def set_image_consent(farm_id: int, payload: ImageConsent):
    with db.conn() as c:
        farm = db.rows(c, "SELECT id FROM farms WHERE id=?", (farm_id,))
        if not farm:
            raise HTTPException(404, "farm not found")
        if not payload.enabled:
            _delete_farm_images(c, farm_id)
        cur = c.execute("UPDATE farms SET image_consent=? WHERE id=?", (int(payload.enabled), farm_id))
    return {"farm_id": farm_id, "image_consent": payload.enabled}


@router.get("/risk")
def observed_activity(circle_id: int | None = None, days: int = 30):
    """Historical observations only; this deliberately does not claim to forecast wildlife risk."""
    days = max(1, min(days, 90))
    since = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat(timespec="seconds")
    year_since = (datetime.now(timezone.utc) - timedelta(days=365)).isoformat(timespec="seconds")
    where = "f.circle_id=?" if circle_id is not None else "1=1"
    with db.conn() as c:
        alerts = db.rows(
            c,
            "SELECT f.id AS farm_id,f.name AS farm_name,f.lat,f.lon,COUNT(a.id) AS alert_count "
            "FROM farms f LEFT JOIN alerts a ON a.farm_id=f.id AND a.created_at>=? "
            f"WHERE {where} GROUP BY f.id ORDER BY alert_count DESC",
            (since, circle_id) if circle_id is not None else (since,),
        )
        sightings = db.rows(
            c,
            "SELECT f.id AS farm_id,COUNT(s.id) AS sighting_count FROM farms f "
            "LEFT JOIN sightings s ON s.farm_id=f.id AND s.created_at>=? "
            f"WHERE {where} GROUP BY f.id",
            (since, circle_id) if circle_id is not None else (since,),
        )
        species = db.rows(
            c,
            "SELECT a.species,COUNT(*) AS count FROM alerts a JOIN farms f ON f.id=a.farm_id "
            f"WHERE a.created_at>=? AND {where} GROUP BY a.species ORDER BY count DESC",
            (since, circle_id) if circle_id is not None else (since,),
        )
        monthly = db.rows(
            c,
            "SELECT month,SUM(alerts) AS alerts,SUM(sightings) AS sightings FROM ("
            "SELECT substr(a.created_at,1,7) AS month,COUNT(*) AS alerts,0 AS sightings "
            "FROM alerts a JOIN farms f ON f.id=a.farm_id "
            f"WHERE a.created_at>=? AND {where} GROUP BY month "
            "UNION ALL "
            "SELECT substr(s.created_at,1,7) AS month,0 AS alerts,COUNT(*) AS sightings "
            "FROM sightings s JOIN farms f ON f.id=s.farm_id "
            f"WHERE s.created_at>=? AND {where} GROUP BY month"
            ") GROUP BY month ORDER BY month",
            (year_since, circle_id, year_since, circle_id)
            if circle_id is not None else (year_since, year_since),
        )
    sighting_counts = {row["farm_id"]: row["sighting_count"] for row in sightings}
    for farm in alerts:
        farm["sighting_count"] = sighting_counts.get(farm["farm_id"], 0)
        farm["reported_activity"] = farm["alert_count"] + farm["sighting_count"]
    return {
        "days": days,
        "basis": "Recorded alerts and farmer sightings only; historical activity, not a forecast.",
        "by_farm": alerts,
        "by_species": species,
        "monthly_activity": monthly,
        "total_alerts": sum(farm["alert_count"] for farm in alerts),
        "total_sightings": sum(farm["sighting_count"] for farm in alerts),
    }
