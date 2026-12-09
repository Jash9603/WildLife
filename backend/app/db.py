"""Tiny SQLite layer (stdlib only). One connection per call; WAL mode so reads never block writes."""
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone

from .config import DB_PATH, UPLOAD_DIR

SCHEMA = """
CREATE TABLE IF NOT EXISTS circles (id INTEGER PRIMARY KEY, name TEXT NOT NULL, village TEXT);
CREATE TABLE IF NOT EXISTS farms (
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, owner TEXT, language TEXT DEFAULT 'en',
  lat REAL, lon REAL, circle_id INTEGER REFERENCES circles(id), telegram_chat_id TEXT,
  image_consent INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS alerts (
  id INTEGER PRIMARY KEY, farm_id INTEGER REFERENCES farms(id), created_at TEXT NOT NULL,
  species TEXT NOT NULL, tier INTEGER NOT NULL, colour TEXT NOT NULL, confidence REAL,
  probs TEXT, image_file TEXT, heatmap_file TEXT, box TEXT, message TEXT, language TEXT,
  acknowledged_at TEXT, source TEXT DEFAULT 'camera', status TEXT NOT NULL DEFAULT 'open',
  resolved_at TEXT, uncertain INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS feedback (
  id INTEGER PRIMARY KEY, alert_id INTEGER REFERENCES alerts(id), created_at TEXT NOT NULL,
  verdict TEXT NOT NULL,              -- correct | wrong
  corrected_species TEXT,             -- only for wrong
  status TEXT NOT NULL,               -- accepted | needs_review | rejected
  reason TEXT, image_file TEXT);
CREATE TABLE IF NOT EXISTS outbox (
  id INTEGER PRIMARY KEY, created_at TEXT NOT NULL, farm_id INTEGER, alert_id INTEGER,
  kind TEXT, language TEXT, colour TEXT, text TEXT, image_file TEXT, delivered INTEGER DEFAULT 0,
  channel TEXT DEFAULT 'simulated', attempts INTEGER DEFAULT 0, last_error TEXT);
CREATE TABLE IF NOT EXISTS sightings (
  id INTEGER PRIMARY KEY, farm_id INTEGER, created_at TEXT NOT NULL, species TEXT, note TEXT,
  image_file TEXT, lat REAL, lon REAL, client_id TEXT);
CREATE TABLE IF NOT EXISTS devices (
  id INTEGER PRIMARY KEY, farm_id INTEGER NOT NULL REFERENCES farms(id), name TEXT NOT NULL,
  last_seen TEXT, battery_percent REAL, signal_percent REAL, firmware TEXT DEFAULT 'demo',
  deterrents_enabled INTEGER NOT NULL DEFAULT 1,
  UNIQUE(farm_id, name));
CREATE TABLE IF NOT EXISTS deterrent_actions (
  id INTEGER PRIMARY KEY,
  farm_id INTEGER NOT NULL REFERENCES farms(id),
  device_id INTEGER NOT NULL REFERENCES devices(id),
  species TEXT NOT NULL, actuator TEXT NOT NULL, status TEXT NOT NULL,
  created_at TEXT NOT NULL, expires_at TEXT NOT NULL,
  started_at TEXT, ends_at TEXT, ended_at TEXT,
  duration_seconds INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS ix_deterrent_actions_farm ON deterrent_actions(farm_id, status);
CREATE INDEX IF NOT EXISTS ix_alerts_farm ON alerts(farm_id, created_at);
"""


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@contextmanager
def conn():
    c = sqlite3.connect(DB_PATH)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA journal_mode=WAL")
    c.execute("PRAGMA foreign_keys=ON")
    try:
        yield c
        c.commit()
    finally:
        c.close()


def init():
    with conn() as c:
        c.executescript(SCHEMA)
        outbox_columns = {row["name"] for row in c.execute("PRAGMA table_info(outbox)")}
        if "attempts" not in outbox_columns:
            c.execute("ALTER TABLE outbox ADD COLUMN attempts INTEGER DEFAULT 0")
        if "last_error" not in outbox_columns:
            c.execute("ALTER TABLE outbox ADD COLUMN last_error TEXT")
        migrations = {
            "farms": {"image_consent": "INTEGER NOT NULL DEFAULT 0"},
            "sightings": {"client_id": "TEXT"},
            "devices": {"deterrents_enabled": "INTEGER NOT NULL DEFAULT 1"},
            "alerts": {
                "status": "TEXT NOT NULL DEFAULT 'open'",
                "resolved_at": "TEXT",
                "uncertain": "INTEGER NOT NULL DEFAULT 0",
            },
        }
        for table, columns in migrations.items():
            existing = {row["name"] for row in c.execute(f"PRAGMA table_info({table})")}
            for name, declaration in columns.items():
                if name not in existing:
                    c.execute(f"ALTER TABLE {table} ADD COLUMN {name} {declaration}")
        c.execute(
            "UPDATE alerts SET status='acknowledged' "
            "WHERE acknowledged_at IS NOT NULL AND status='open'"
        )
        c.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS ix_sightings_client_id "
            "ON sightings(client_id) WHERE client_id IS NOT NULL"
        )
        if c.execute("SELECT COUNT(*) FROM farms").fetchone()[0] == 0:
            seed(c)
        if c.execute("SELECT COUNT(*) FROM devices").fetchone()[0] == 0:
            c.execute(
                "INSERT INTO devices(farm_id,name,last_seen,battery_percent,signal_percent) "
                "SELECT id, 'Demo camera', ?, 100, 85 FROM farms",
                (now(),),
            )


def cleanup_media(retention_days: int) -> int:
    cutoff = (datetime.now(timezone.utc) - timedelta(days=retention_days)).timestamp()
    expired = []
    for path in UPLOAD_DIR.iterdir():
        if path.is_file() and path.name.startswith(("cap_", "heat_", "sight_")) and path.suffix.lower() == ".jpg":
            if path.stat().st_mtime < cutoff:
                path.unlink()
                expired.append(path.name)
    if not expired:
        return 0

    refs = (
        ("alerts", "image_file"),
        ("alerts", "heatmap_file"),
        ("feedback", "image_file"),
        ("outbox", "image_file"),
        ("sightings", "image_file"),
    )
    with conn() as c:
        for start in range(0, len(expired), 500):
            batch = expired[start:start + 500]
            placeholders = ",".join("?" for _ in batch)
            for table, column in refs:
                c.execute(
                    f"UPDATE {table} SET {column}=NULL WHERE {column} IN ({placeholders})",
                    batch,
                )
    return len(expired)


def seed(c):
    """Demo villages so the dashboard is not empty. Clearly labelled demo data."""
    c.execute("INSERT INTO circles(id,name,village) VALUES (1,'Hosahalli Alert Circle','Hosahalli (demo)')")
    c.execute("INSERT INTO circles(id,name,village) VALUES (2,'Kallur Alert Circle','Kallur (demo)')")
    farms = [
        ("Ravi's Farm", "Ravi Gowda", "kn", 12.9716, 77.5946, 1),
        ("Lakshmi's Orchard", "Lakshmi Bai", "kn", 12.9760, 77.6010, 1),
        ("Sharma Fields", "Anil Sharma", "hi", 12.9680, 77.5900, 1),
        ("Patil Farm", "Sunil Patil", "mr", 15.3173, 75.7139, 2),
        ("Deshmukh Fields", "Meera Deshmukh", "mr", 15.3210, 75.7200, 2),
    ]
    c.executemany("INSERT INTO farms(name,owner,language,lat,lon,circle_id) VALUES (?,?,?,?,?,?)", farms)


def rows(c, sql, args=()):
    return [dict(r) for r in c.execute(sql, args).fetchall()]


def dumps(o) -> str:
    return json.dumps(o, ensure_ascii=False)
