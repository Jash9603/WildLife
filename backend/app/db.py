"""Tiny SQLite layer (stdlib only). One connection per call; WAL mode so reads never block writes."""
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone

from .config import DB_PATH

SCHEMA = """
CREATE TABLE IF NOT EXISTS circles (id INTEGER PRIMARY KEY, name TEXT NOT NULL, village TEXT);
CREATE TABLE IF NOT EXISTS farms (
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, owner TEXT, language TEXT DEFAULT 'en',
  lat REAL, lon REAL, circle_id INTEGER REFERENCES circles(id), telegram_chat_id TEXT);
CREATE TABLE IF NOT EXISTS alerts (
  id INTEGER PRIMARY KEY, farm_id INTEGER REFERENCES farms(id), created_at TEXT NOT NULL,
  species TEXT NOT NULL, tier INTEGER NOT NULL, colour TEXT NOT NULL, confidence REAL,
  probs TEXT, image_file TEXT, heatmap_file TEXT, box TEXT, message TEXT, language TEXT,
  acknowledged_at TEXT, source TEXT DEFAULT 'camera');
CREATE TABLE IF NOT EXISTS feedback (
  id INTEGER PRIMARY KEY, alert_id INTEGER REFERENCES alerts(id), created_at TEXT NOT NULL,
  verdict TEXT NOT NULL,              -- correct | wrong
  corrected_species TEXT,             -- only for wrong
  status TEXT NOT NULL,               -- accepted | needs_review | rejected
  reason TEXT, image_file TEXT);
CREATE TABLE IF NOT EXISTS outbox (
  id INTEGER PRIMARY KEY, created_at TEXT NOT NULL, farm_id INTEGER, alert_id INTEGER,
  kind TEXT,                          -- alert | circle | summary
  language TEXT, colour TEXT, text TEXT, image_file TEXT, delivered INTEGER DEFAULT 0, channel TEXT DEFAULT 'simulated');
CREATE TABLE IF NOT EXISTS sightings (
  id INTEGER PRIMARY KEY, farm_id INTEGER, created_at TEXT NOT NULL, species TEXT, note TEXT,
  image_file TEXT, lat REAL, lon REAL);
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
        if c.execute("SELECT COUNT(*) FROM farms").fetchone()[0] == 0:
            seed(c)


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
