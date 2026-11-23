from fastapi import APIRouter

from .. import db

router = APIRouter(tags=["stats"])


@router.get("/stats")
def stats():
    """Headline numbers for the dashboard + the pilot indicators we can measure from message timestamps."""
    with db.conn() as c:
        one = lambda sql: c.execute(sql).fetchone()[0]  # noqa: E731
        total = one("SELECT COUNT(*) FROM alerts")
        by_colour = {r["colour"]: r["n"] for r in db.rows(c, "SELECT colour, COUNT(*) n FROM alerts GROUP BY colour")}
        fb = {r["status"]: r["n"] for r in db.rows(c, "SELECT status, COUNT(*) n FROM feedback GROUP BY status")}
        verdicts = {r["verdict"]: r["n"] for r in db.rows(c, "SELECT verdict, COUNT(*) n FROM feedback GROUP BY verdict")}
        resp = c.execute("SELECT AVG((julianday(acknowledged_at)-julianday(created_at))*24*60) FROM alerts WHERE acknowledged_at IS NOT NULL").fetchone()[0]
        acked = one("SELECT COUNT(*) FROM alerts WHERE acknowledged_at IS NOT NULL")
        unresolved = one("SELECT COUNT(*) FROM alerts WHERE status!='resolved'")
        delivery_failed = one("SELECT COUNT(*) FROM outbox WHERE channel='telegram_failed'")
        delivery_total = one("SELECT COUNT(*) FROM outbox WHERE channel IN ('telegram','telegram_failed')")
        devices_online = one(
            "SELECT COUNT(*) FROM devices WHERE julianday(last_seen)>=julianday('now','-10 minutes')"
        )
        devices_total = one("SELECT COUNT(*) FROM devices")
        per_day = db.rows(c, "SELECT substr(created_at,1,10) AS day, COUNT(*) n FROM alerts GROUP BY day ORDER BY day DESC LIMIT 14")
        top = db.rows(c, "SELECT species, COUNT(*) n FROM alerts GROUP BY species ORDER BY n DESC LIMIT 8")
        wrong = verdicts.get("wrong", 0)
        return {
            "alerts_total": total, "by_colour": by_colour, "farms": one("SELECT COUNT(*) FROM farms"),
            "feedback": fb, "feedback_verdicts": verdicts,
            "farmer_agreement_rate": (verdicts.get("correct", 0) / (verdicts.get("correct", 0) + wrong)) if (verdicts.get("correct", 0) + wrong) else None,
            "alert_engagement_rate": (acked / total) if total else None,
            "avg_response_minutes": resp, "per_day": per_day[::-1], "top_species": top,
            "unresolved_incidents": unresolved,
            "delivery_failure_rate": delivery_failed / delivery_total if delivery_total else None,
            "devices_online": devices_online, "devices_total": devices_total,
        }
