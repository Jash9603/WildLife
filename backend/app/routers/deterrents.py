"""Operator confirmation and audit history for the deterrent simulator."""
from datetime import datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from .. import db, deterrents

router = APIRouter(tags=["simulated-deterrents"])


class Decision(BaseModel):
    action: Literal["start", "skip", "stop"]
    confirmed_clear: bool = Field(default=False, strict=True)


@router.get("/deterrents")
def history():
    with db.conn() as c:
        deterrents.advance(c, datetime.now(timezone.utc).isoformat())
        return db.rows(
            c,
            "SELECT a.*, f.name AS farm_name, d.name AS device_name "
            "FROM deterrent_actions a JOIN farms f ON f.id=a.farm_id "
            "JOIN devices d ON d.id=a.device_id "
            "ORDER BY (a.status IN ('pending','running')) DESC, a.id DESC LIMIT 100",
        )


@router.post("/deterrents/{action_id}/decision")
def decide(action_id: int, decision: Decision):
    with db.conn() as c:
        c.execute("BEGIN IMMEDIATE")
        now = datetime.now(timezone.utc)
        timestamp = now.isoformat()
        deterrents.advance(c, timestamp)
        action = c.execute(
            "SELECT a.*, d.last_seen, d.firmware, d.deterrents_enabled FROM deterrent_actions a "
            "JOIN devices d ON d.id=a.device_id WHERE a.id=?", (action_id,),
        ).fetchone()
        if action is None:
            raise HTTPException(404, "Recommendation not found.")
        required_status = "running" if decision.action == "stop" else "pending"
        if action["status"] != required_status:
            raise HTTPException(409, "This recommendation is no longer available for that action.")
        if decision.action == "start":
            if not decision.confirmed_clear:
                raise HTTPException(422, "Confirm the animal and that the area is clear.")
            if action["firmware"] != "demo" or not action["deterrents_enabled"]:
                raise HTTPException(409, "Deterrents are disabled on this controller.")
            if not deterrents.device_online(action["last_seen"], now):
                raise HTTPException(409, "The demo controller is offline.")
            if deterrents.on_cooldown(c, action["farm_id"], now):
                raise HTTPException(409, "This farm is in cooldown after a simulation.")
            ends_at = (now + timedelta(seconds=action["duration_seconds"])).isoformat()
            c.execute(
                "UPDATE deterrent_actions SET status='running', started_at=?, ends_at=? WHERE id=?",
                (timestamp, ends_at, action_id),
            )
        else:
            status = "stopped" if decision.action == "stop" else "skipped"
            c.execute(
                "UPDATE deterrent_actions SET status=?, ended_at=? WHERE id=?",
                (status, timestamp, action_id),
            )
        return dict(c.execute("SELECT * FROM deterrent_actions WHERE id=?", (action_id,)).fetchone())


class DeviceSetting(BaseModel):
    enabled: bool = Field(strict=True)


@router.put("/devices/{device_id}/deterrents")
def set_enabled(device_id: int, setting: DeviceSetting):
    with db.conn() as c:
        c.execute("BEGIN IMMEDIATE")
        now = datetime.now(timezone.utc).isoformat()
        deterrents.advance(c, now)
        updated = c.execute(
            "UPDATE devices SET deterrents_enabled=? WHERE id=? AND firmware='demo'",
            (int(setting.enabled), device_id),
        )
        if not updated.rowcount:
            raise HTTPException(404, "Demo controller not found.")
        if not setting.enabled:
            c.execute(
                "UPDATE deterrent_actions SET status='disabled', ended_at=? "
                "WHERE device_id=? AND status IN ('pending','running')", (now, device_id),
            )
    return {"enabled": setting.enabled}
