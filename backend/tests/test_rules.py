"""Rule tests that need no model: Tap-to-Teach guard, translations, DB bootstrap."""
import asyncio
from io import BytesIO
import os
import tempfile
import time

import pytest

os.environ["WILDGUARD_DATA_DIR"] = tempfile.mkdtemp()

from app import config, db, i18n, services  # noqa: E402
from app.inference import is_uncertain  # noqa: E402
from app.uploads import MAX_IMAGE_BYTES, read_image_upload  # noqa: E402

TIERS = {"snake": 3, "big_cat": 3, "deer": 1, "hare": 1, "person": 0, "livestock": 0, "fox_wolf": 2}


def test_correct_tap_is_accepted():
    assert services.judge_feedback("deer", 1, "correct", None, TIERS)[0] == "accepted"


def test_tap_cannot_lower_red_alarm():
    status, why = services.judge_feedback("snake", 3, "wrong", "hare", TIERS)
    assert status == "needs_review" and "Tier 3" in why


def test_wrong_tap_on_non_red_alert_is_accepted():
    assert services.judge_feedback("deer", 1, "wrong", "livestock", TIERS)[0] == "accepted"


def test_red_to_red_correction_is_accepted():
    assert services.judge_feedback("snake", 3, "wrong", "big_cat", TIERS)[0] == "accepted"


def test_other_species_goes_to_review():
    assert services.judge_feedback("deer", 1, "wrong", "other", TIERS)[0] == "needs_review"


def test_every_class_has_text_in_every_language():
    for cls, names in i18n.SPECIES.items():
        assert set(names) == set(i18n.LANGUAGES), cls
    for colour in ("RED", "ORANGE", "YELLOW", "CIRCLE"):
        for lang in i18n.LANGUAGES:
            assert i18n.alert_text(colour, "snake", lang, farm="X")


def test_db_seed():
    db.init()
    with db.conn() as c:
        assert len(db.rows(c, "SELECT * FROM farms")) == 5
        assert len(db.rows(c, "SELECT * FROM devices")) == 5


def test_uncertainty_flag_is_cautious_for_low_confidence_or_close_predictions():
    assert is_uncertain([{"prob": 0.54}, {"prob": 0.2}])
    assert is_uncertain([{"prob": 0.7}, {"prob": 0.61}])
    assert not is_uncertain([{"prob": 0.8}, {"prob": 0.1}])


def test_pilot_operations_and_incident_lifecycle(monkeypatch, tmp_path):
    import httpx
    from app.main import app

    monkeypatch.setattr(config, "UPLOAD_DIR", tmp_path)
    db.init()

    async def check():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            devices = (await client.get("/api/devices")).json()
            assert len(devices) == 5
            heartbeat = await client.post(
                f"/api/devices/{devices[0]['id']}/heartbeat",
                json={"battery_percent": 72, "signal_percent": 64},
            )
            assert heartbeat.status_code == 200
            assert heartbeat.json()["battery_percent"] == 72

            consent = await client.put(
                "/api/farms/1/image-consent", json={"enabled": True}
            )
            assert consent.status_code == 200
            assert consent.json()["image_consent"] is True

            with db.conn() as c:
                cur = c.execute(
                    "INSERT INTO alerts(farm_id,created_at,species,tier,colour,confidence) "
                    "VALUES (?,?,?,?,?,?)",
                    (1, db.now(), "deer", 1, "YELLOW", 0.8),
                )
                alert_id = cur.lastrowid

            ack = await client.post(f"/api/alerts/{alert_id}/ack")
            assert ack.status_code == 200
            alert = (await client.get("/api/alerts")).json()[0]
            assert alert["status"] == "acknowledged"

            resolved = await client.post(f"/api/alerts/{alert_id}/resolve")
            assert resolved.status_code == 200
            alert = (await client.get("/api/alerts")).json()[0]
            assert alert["status"] == "resolved"

            risk = await client.get("/api/risk?circle_id=1&days=30")
            assert risk.status_code == 200
            assert risk.json()["total_alerts"] == 1
            assert "not a forecast" in risk.json()["basis"]
            assert risk.json()["monthly_activity"]

            image = tmp_path / "consent-image.jpg"
            image.write_bytes(b"demo image")
            with db.conn() as c:
                c.execute(
                    "UPDATE alerts SET image_file=?,heatmap_file=? WHERE id=?",
                    (image.name, image.name, alert_id),
                )
                c.execute(
                    "INSERT INTO outbox(created_at,farm_id,alert_id,image_file) VALUES (?,?,?,?)",
                    (db.now(), 1, alert_id, image.name),
                )
            revoked = await client.put("/api/farms/1/image-consent", json={"enabled": False})
            assert revoked.status_code == 200 and not image.exists()
            with db.conn() as c:
                assert db.rows(c, "SELECT image_file,heatmap_file FROM alerts WHERE id=?", (alert_id,))[0] == {
                    "image_file": None, "heatmap_file": None,
                }
                assert db.rows(c, "SELECT image_file FROM outbox WHERE alert_id=?", (alert_id,))[0]["image_file"] is None

            sighting = await client.post(
                "/api/sightings",
                data={"farm_id": 1, "species": "deer", "note": "near field", "client_id": "offline-demo-1"},
            )
            duplicate = await client.post(
                "/api/sightings",
                data={"farm_id": 1, "species": "deer", "note": "near field", "client_id": "offline-demo-1"},
            )
            assert sighting.status_code == duplicate.status_code == 201
            assert duplicate.json()["duplicate"] is True
            with db.conn() as c:
                assert c.execute(
                    "SELECT COUNT(*) FROM sightings WHERE client_id='offline-demo-1'"
                ).fetchone()[0] == 1

    asyncio.run(check())


def test_upload_requires_a_valid_image_and_enforces_size_limit():
    from fastapi import UploadFile, HTTPException
    from PIL import Image

    image = BytesIO()
    Image.new("RGB", (2, 2)).save(image, format="JPEG")
    data, decoded = asyncio.run(read_image_upload(UploadFile(filename="valid.jpg", file=BytesIO(image.getvalue()))))
    assert data and decoded.size == (2, 2)

    with pytest.raises(HTTPException) as invalid:
        asyncio.run(read_image_upload(UploadFile(filename="invalid.jpg", file=BytesIO(b"not an image"))))
    assert invalid.value.status_code == 400

    with pytest.raises(HTTPException) as oversized:
        asyncio.run(read_image_upload(
            UploadFile(filename="large.jpg", file=BytesIO(b"x" * (MAX_IMAGE_BYTES + 1)))
        ))
    assert oversized.value.status_code == 413


def test_alert_images_are_not_saved_by_default(monkeypatch):
    import numpy as np
    from PIL import Image

    monkeypatch.setattr(config, "STORE_IMAGES", False)
    monkeypatch.setattr(config, "COOLDOWN_SECONDS", 0)
    db.init()
    prediction = {
        "tier": 1,
        "species": "deer",
        "colour": "YELLOW",
        "confidence": 0.9,
        "probs": {"deer": 0.9},
        "image": Image.new("RGB", (4, 4)),
        "cam": np.ones((4, 4), dtype=np.float32),
    }
    with db.conn() as c:
        farm = db.rows(c, "SELECT * FROM farms LIMIT 1")[0]
        services.raise_alert(c, farm, prediction)
        alert = db.rows(c, "SELECT image_file,heatmap_file FROM alerts ORDER BY id DESC LIMIT 1")[0]
    assert alert == {"image_file": None, "heatmap_file": None}


def test_images_require_both_global_enablement_and_farm_consent(monkeypatch):
    import numpy as np
    from PIL import Image

    monkeypatch.setattr(config, "STORE_IMAGES", True)
    monkeypatch.setattr(config, "COOLDOWN_SECONDS", 0)
    saved = []
    monkeypatch.setattr(services, "save_image", lambda _image, prefix: saved.append(prefix) or f"{prefix}.jpg")
    db.init()
    prediction = {
        "tier": 1,
        "species": "deer",
        "colour": "YELLOW",
        "confidence": 0.9,
        "probs": {"deer": 0.9},
        "image": Image.new("RGB", (4, 4)),
        "cam": np.ones((4, 4), dtype=np.float32),
    }
    with db.conn() as c:
        farm = db.rows(c, "SELECT * FROM farms LIMIT 1")[0]
        farm["image_consent"] = 1
        alert = services.raise_alert(c, farm, prediction)
    assert saved == ["cap", "heat"]
    assert alert["image_file"] == "cap.jpg"
    assert alert["heatmap_file"] == "heat.jpg"


def test_media_cleanup_removes_expired_files_and_database_references(monkeypatch, tmp_path):
    monkeypatch.setattr(db, "UPLOAD_DIR", tmp_path)
    expired = tmp_path / "cap_expired.jpg"
    expired.write_bytes(b"old")
    old_time = time.time() - 2 * 24 * 60 * 60
    os.utime(expired, (old_time, old_time))
    (tmp_path / "other.jpg").write_bytes(b"keep")

    db.init()
    with db.conn() as c:
        c.execute(
            "INSERT INTO alerts(farm_id,created_at,species,tier,colour,image_file) VALUES (1,?,?,?,?,?)",
            (db.now(), "deer", 1, "YELLOW", expired.name),
        )

    assert db.cleanup_media(1) == 1
    assert not expired.exists()
    assert (tmp_path / "other.jpg").exists()
    with db.conn() as c:
        assert db.rows(c, "SELECT image_file FROM alerts ORDER BY id DESC LIMIT 1")[0]["image_file"] is None


def test_failed_telegram_send_is_recorded_and_can_be_retried(monkeypatch):
    monkeypatch.setattr(config, "TELEGRAM_BOT_TOKEN", "test-token")
    monkeypatch.setattr(services, "_telegram_send", lambda *args: (False, "Telegram returned HTTP 500"))
    db.init()
    with db.conn() as c:
        farm = db.rows(c, "SELECT * FROM farms LIMIT 1")[0]
        farm["telegram_chat_id"] = "test-chat"
        services.queue_message(
            c, farm=farm, alert_id=None, kind="alert", colour="RED",
            text="Test alert", image_file=None,
        )
        message = db.rows(c, "SELECT * FROM outbox ORDER BY id DESC LIMIT 1")[0]
        assert message["channel"] == "telegram_failed"
        assert message["attempts"] == 1
        assert message["last_error"] == "Telegram returned HTTP 500"

        monkeypatch.setattr(services, "_telegram_send", lambda *args: (True, None))
        services.retry_outbox(c, message, farm)
        retried = db.rows(c, "SELECT * FROM outbox WHERE id=?", (message["id"],))[0]
    assert retried["delivered"] == 1
    assert retried["channel"] == "telegram"
    assert retried["attempts"] == 2
    assert retried["last_error"] is None
