from fastapi import APIRouter, HTTPException

from .. import db

router = APIRouter(tags=["alerts"])


@router.get("/alerts")
def list_alerts(farm_id: int | None = None, circle_id: int | None = None, min_tier: int = 1, limit: int = 100):
    sql = ("SELECT a.id,a.farm_id,f.name AS farm_name,a.created_at,a.species,a.tier,a.colour,a.confidence,a.image_file,"
           "a.heatmap_file,a.box,a.message,a.language,a.acknowledged_at,a.source,a.status,a.uncertain,a.resolved_at,"
           "(SELECT verdict FROM feedback WHERE alert_id=a.id ORDER BY id DESC LIMIT 1) AS verdict "
           "FROM alerts a JOIN farms f ON f.id=a.farm_id WHERE a.tier>=?")
    args: list = [min_tier]
    if farm_id:
        sql += " AND a.farm_id=?"
        args.append(farm_id)
    if circle_id:
        sql += " AND f.circle_id=?"
        args.append(circle_id)
    sql += " ORDER BY a.id DESC LIMIT ?"
    args.append(min(limit, 500))
    with db.conn() as c:
        return db.rows(c, sql, args)


@router.get("/alerts/{alert_id}")
def get_alert(alert_id: int):
    with db.conn() as c:
        r = db.rows(c, "SELECT a.*, f.name AS farm_name FROM alerts a JOIN farms f ON f.id=a.farm_id WHERE a.id=?", (alert_id,))
    if not r:
        raise HTTPException(404, "alert not found")
    return r[0]


@router.post("/alerts/{alert_id}/ack")
def acknowledge(alert_id: int):
    """Farmer acted on the alert - the gap between created_at and acknowledged_at is the 'response time' pilot indicator."""
    with db.conn() as c:
        cur = c.execute(
            "UPDATE alerts SET acknowledged_at=?,status=CASE WHEN status='open' THEN 'acknowledged' ELSE status END "
            "WHERE id=? AND acknowledged_at IS NULL",
            (db.now(), alert_id),
        )
        if cur.rowcount == 0 and not db.rows(c, "SELECT 1 FROM alerts WHERE id=?", (alert_id,)):
            raise HTTPException(404, "alert not found")
    return {"ok": True}


@router.post("/alerts/{alert_id}/resolve")
def resolve(alert_id: int):
    with db.conn() as c:
        cur = c.execute(
            "UPDATE alerts SET status='resolved',resolved_at=COALESCE(resolved_at,?) WHERE id=?",
            (db.now(), alert_id),
        )
        if cur.rowcount == 0:
            raise HTTPException(404, "alert not found")
    return {"ok": True, "status": "resolved"}
