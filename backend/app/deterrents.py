"""Server-side selection and time limits for simulated farm deterrents."""
from datetime import datetime, timedelta, timezone

DEVICE_TIMEOUT = timedelta(minutes=10)
CONFIRMATION_WINDOW = timedelta(seconds=90)
COOLDOWN = timedelta(seconds=60)
DURATIONS = {"speaker": 3, "sprinkler": 5}


def device_online(last_seen, now=None):
    if not last_seen:
        return False
    seen = datetime.fromisoformat(last_seen)
    if seen.tzinfo is None:
        seen = seen.replace(tzinfo=timezone.utc)
    return timedelta(0) <= (now or datetime.now(timezone.utc)) - seen <= DEVICE_TIMEOUT


def selection(pred):
    species = pred["species"]
    if pred["tier"] >= 2:
        return "warning", "Keep people and pets away. Follow the wildlife alert."
    if pred["uncertain"] or species != pred["top1_species"]:
        return "idle", "Verify the detection before considering a deterrent."
    if species == "bird" and pred["tier"] == 0:
        return "speaker", "Confirm crop-raiding birds and clear surroundings before simulating a speaker."
    if species in {"deer", "hare"} and pred["tier"] == 1:
        return "sprinkler", "Confirm the animal and that the sprinkler zone is clear of people and livestock."
    if species == "boar_pig":
        return "warning", "Keep a safe distance and follow the alert."
    return "idle", "No local deterrent is recommended."


def advance(c, now):
    c.execute(
        "UPDATE deterrent_actions SET status='expired', ended_at=expires_at "
        "WHERE status='pending' AND expires_at<=?", (now,)
    )
    c.execute(
        "UPDATE deterrent_actions SET status='completed', ended_at=ends_at "
        "WHERE status='running' AND ends_at<=?", (now,)
    )


def recommend(c, farm_id, pred, *, record):
    actuator, reason = selection(pred)
    result = {"action": actuator, "reason": reason, "id": None}
    if not record:
        return result

    now = datetime.now(timezone.utc)
    timestamp = now.isoformat()
    advance(c, timestamp)
    # A new frame supersedes an older recommendation, even when it suggests no action.
    c.execute(
        "UPDATE deterrent_actions SET status='superseded', ended_at=? "
        "WHERE farm_id=? AND status IN ('pending','running')", (timestamp, farm_id)
    )
    if actuator not in DURATIONS:
        return result

    devices = c.execute(
        "SELECT id, last_seen FROM devices WHERE farm_id=? AND firmware='demo' AND deterrents_enabled=1 ORDER BY id",
        (farm_id,),
    )
    device = next((row for row in devices if device_online(row["last_seen"], now)), None)
    if not device:
        return {**result, "reason": f"{reason} No enabled, online demo controller is available."}

    expires_at = (now + CONFIRMATION_WINDOW).isoformat()
    action = c.execute(
        "INSERT INTO deterrent_actions(farm_id,device_id,species,actuator,status,created_at,"
        "expires_at,duration_seconds) VALUES (?,?,?,?,'pending',?,?,?)",
        (farm_id, device["id"], pred["species"], actuator, timestamp, expires_at, DURATIONS[actuator]),
    )
    return {**result, "id": action.lastrowid, "expires_at": expires_at}


def on_cooldown(c, farm_id, now):
    cutoff = (now - COOLDOWN).isoformat()
    return c.execute(
        "SELECT 1 FROM deterrent_actions WHERE farm_id=? AND started_at IS NOT NULL "
        "AND (ended_at IS NULL OR ended_at>?) LIMIT 1", (farm_id, cutoff)
    ).fetchone() is not None
