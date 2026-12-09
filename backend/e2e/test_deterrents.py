"""Browser tests against Vite, FastAPI, SQLite, and the bundled model."""
from importlib import import_module
from io import BytesIO
import os
from pathlib import Path
import socket
import subprocess
import threading
import time

import httpx
import numpy as np
from PIL import Image
from playwright.sync_api import expect, sync_playwright
import pytest
import torch
import uvicorn

from app import config, db

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def app_url(monkeypatch, tmp_path):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "test.db")
    monkeypatch.setattr(db, "UPLOAD_DIR", tmp_path)
    monkeypatch.setattr(config, "STORE_IMAGES", False)
    monkeypatch.setattr(config, "TELEGRAM_BOT_TOKEN", "")
    threads = torch.get_num_threads()
    torch.set_num_threads(1)
    with socket.socket() as api_socket, socket.socket() as ui_socket:
        api_socket.bind(("127.0.0.1", 0))
        api_socket.listen()
        ui_socket.bind(("127.0.0.1", 0))
        port = ui_socket.getsockname()[1]
        ui_socket.close()
        api_port = api_socket.getsockname()[1]
        app = import_module("app.main").app
        server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
        thread = threading.Thread(target=server.run, kwargs={"sockets": [api_socket]}, daemon=True)
        thread.start()
        vite = subprocess.Popen(
            ["node", "node_modules/vite/bin/vite.js", "--host", "127.0.0.1", "--port", str(port), "--strictPort"],
            cwd=ROOT / "frontend",
            env={**os.environ, "VITE_BACKEND_URL": f"http://127.0.0.1:{api_port}"},
        )
        url = f"http://127.0.0.1:{port}"
        try:
            deadline = time.monotonic() + 30
            while time.monotonic() < deadline:
                if not thread.is_alive() or vite.poll() is not None:
                    pytest.fail("Vite or FastAPI exited before startup.")
                try:
                    response = httpx.get(f"{url}/api/health", timeout=1)
                    if response.is_success and response.json()["status"] == "ok":
                        break
                except (httpx.TransportError, ValueError):
                    pass
                time.sleep(0.1)
            else:
                pytest.fail("Vite and FastAPI did not become ready.")
            yield url
        finally:
            vite.terminate()
            vite.wait(timeout=10)
            server.should_exit = True
            thread.join(timeout=10)
            torch.set_num_threads(threads)


@pytest.fixture
def page(app_url):
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH"))
        yield browser.new_context(base_url=app_url, service_workers="block").new_page()
        browser.close()


def upload(page, path):
    with page.expect_response(lambda response: response.url.endswith("/api/predict")) as request:
        page.locator('input[type="file"]').set_input_files(path)
    assert request.value.ok, request.value.text()
    return request.value.json()


def test_real_model_image_upload(page, app_url):
    page.goto(f"{app_url}/#detect")
    expect(page.get_by_role("heading", name="Live Detect")).to_be_visible()
    # Original deer tile from the bundled Grad-CAM gallery, before the heatmap overlay.
    with Image.open(ROOT / "backend/models/reports/gradcam_gallery.jpg") as gallery:
        image = BytesIO()
        gallery.crop((448, 672, 672, 896)).save(image, format="PNG")
    result = upload(page, {"name": "deer.png", "mimeType": "image/png", "buffer": image.getvalue()})
    assert result["species"] == "deer" and result["tier"] == 1
    assert result["deterrent"]["action"] == "sprinkler"
    page.get_by_role("button", name="Review simulation in Pilot Operations").click()
    row = page.get_by_role("article", name=f"Sprinkler recommendation {result['deterrent']['id']}")
    row.get_by_role("checkbox").check()
    row.get_by_role("button", name="Simulate sprinkler").click()
    expect(row.get_by_role("status")).to_contain_text("running")
    expect(row.get_by_role("status")).to_contain_text("completed", timeout=8500)


def test_operator_workflow(page, app_url, monkeypatch):
    predict = import_module("app.routers.predict")
    scenario = {"species": "deer", "tier": 1, "uncertain": False}

    class ControlledModel:
        def predict(self, data):
            species, tier = scenario["species"], scenario["tier"]
            probability = 0.5 if scenario["uncertain"] else 0.9
            colour = ("GREEN", "YELLOW", "ORANGE", "RED")[tier]
            return {
                "image": Image.open(BytesIO(data)).convert("RGB"),
                "species": species, "top1_species": species, "tier": tier, "colour": colour,
                "confidence": probability, "cam": np.zeros((4, 4)),
                "tier_scores": {colour: probability}, "probs": {species: probability},
                "top5": [{"species": species, "prob": probability}, {"species": "dog", "prob": 0.08}],
            }

    monkeypatch.setattr(predict, "get_engine", ControlledModel)
    buffer = BytesIO()
    Image.new("RGB", (32, 32)).save(buffer, format="PNG")
    image = {"name": "frame.png", "mimeType": "image/png", "buffer": buffer.getvalue()}

    def detect(farm=1):
        page.get_by_role("button", name="Live Detect").click()
        page.get_by_role("combobox", name="Camera at:").select_option(str(farm))
        return upload(page, image)

    def review(result):
        page.get_by_role("button", name="Review simulation in Pilot Operations").click()
        return page.get_by_role("article", name=f"recommendation {result['deterrent']['id']}", exact=False)

    def start(action_id, confirmed=True):
        return page.request.post(f"/api/deterrents/{action_id}/decision", data={
            "action": "start", "confirmed_clear": confirmed,
        })

    page.goto(app_url)
    deer = detect()
    deer_id = deer["deterrent"]["id"]
    assert deer["alert"]["id"] and deer["deterrent"]["action"] == "sprinkler"
    row = review(deer)
    button = row.get_by_role("button", name="Simulate sprinkler")
    expect(button).to_be_disabled()
    assert start(deer_id, confirmed=False).status == 422
    row.get_by_role("checkbox").check()
    button.click()
    expect(row.get_by_role("status")).to_contain_text("running")
    assert start(deer_id).status == 409
    row.get_by_role("button", name="Stop simulation").click()
    expect(row.get_by_role("status")).to_contain_text("stopped")

    next_deer = detect()
    assert start(next_deer["deterrent"]["id"]).status == 409

    scenario.update(species="bird", tier=0)
    bird = detect(farm=2)
    assert bird["alert"] is None and bird["deterrent"]["action"] == "speaker"
    bird_row = review(bird)
    expect(bird_row.get_by_role("button", name="Preview test voice")).to_be_visible()
    expect(bird_row.get_by_role("button", name="Simulate speaker")).to_be_disabled()
    bird_row.get_by_role("checkbox", name="I see crop-raiding birds and the area is clear").check()
    bird_row.get_by_role("button", name="Simulate speaker").click()
    expect(bird_row.get_by_role("status")).to_contain_text("running")
    expect(bird_row.get_by_role("status")).to_contain_text("completed", timeout=6500)
    records = page.request.get("/api/deterrents").json()
    assert next(item for item in records if item["id"] == bird["deterrent"]["id"])["status"] == "completed"

    scenario.update(species="snake", tier=3)
    snake = detect()
    assert snake["deterrent"]["action"] == "warning" and snake["deterrent"]["id"] is None
    assert snake["alert"]["id"]
    assert any(row["kind"] == "circle" and row["alert_id"] == snake["alert"]["id"]
               for row in page.request.get("/api/outbox").json())
    expect(page.get_by_role("button", name="Review simulation in Pilot Operations")).to_have_count(0)
    records = page.request.get("/api/deterrents").json()
    assert next(item for item in records if item["id"] == next_deer["deterrent"]["id"])["status"] == "superseded"

    scenario.update(species="hare", tier=1, uncertain=True)
    unclear = detect()
    assert unclear["uncertain"] and unclear["alert"]["id"] and unclear["deterrent"]["id"] is None

    scenario.update(uncertain=False)
    pending = detect(farm=3)["deterrent"]["id"]
    with db.conn() as c:
        c.execute("UPDATE devices SET last_seen=NULL WHERE farm_id=3")
    offline = start(pending)
    assert offline.status == 409 and "offline" in offline.json()["detail"]
    assert detect(farm=3)["deterrent"]["id"] is None

    pending = detect(farm=4)["deterrent"]["id"]
    with db.conn() as c:
        c.execute("UPDATE deterrent_actions SET expires_at='2000-01-01' WHERE id=?", (pending,))
    assert start(pending).status == 409
    records = page.request.get("/api/deterrents").json()
    assert next(item for item in records if item["id"] == pending)["status"] == "expired"

    skipped = detect(farm=5)
    skipped_row = review(skipped)
    skipped_row.get_by_role("button", name="Skip").click()
    expect(skipped_row.get_by_role("status")).to_contain_text("skipped")
    assert start(skipped["deterrent"]["id"]).status == 409

    action = detect(farm=5)
    review(action)
    controller = page.get_by_role("checkbox", name="Enable deterrent simulator for Deshmukh Fields")
    controller.click()
    expect(controller).not_to_be_checked()
    expect(page.get_by_role("article", name=f"recommendation {action['deterrent']['id']}", exact=False)
           .get_by_role("status")).to_contain_text("disabled", timeout=8500)
    assert detect(farm=5)["deterrent"]["id"] is None
