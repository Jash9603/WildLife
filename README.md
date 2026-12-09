# WildGuard — AI Early Warning for Human–Wildlife Conflict

A low-cost "night watchman": a camera names the animal, rates the danger, and sends the farmer a colour-coded alert in their own language — and gets smarter every time the farmer taps **Correct** or **Wrong**. Neighbouring farms are warned through a **Village Alert Circle**.

Full idea: [HWC_AI_Early_Warning_Elaborated_Idea.pdf](HWC_AI_Early_Warning_Elaborated_Idea.pdf) · Every design choice and its reason: [decisions.md](decisions.md)

## Headline results

MobileNetV3-Large (17 MB): 93.9% test accuracy, 89.1% on night/blur/rain-degraded copies, RED-alert recall 97.7% / 96.3%. Honest caveats (tiny test sets for rare animals, Tap-to-Teach gain not demonstrated, INT8 not helpful yet) are in [decisions.md](decisions.md) section F and *Limitations*.

## Folder map

```
SPD/
├── ANIMALS/                 raw photo album (never modified)
├── decisions.md             every decision + WHY, in plain words
├── ml/                      ── the AI pipeline (research code)
│   ├── src/                 config, data loading, degradations, models, tiers, Grad-CAM
│   └── scripts/             01 fetch → 02 clean/split → 03 benchmark → 04 tune alerts
│                            → 05 edge export + Grad-CAM → 06 package → 07 Tap-to-Teach simulation
├── backend/                 ── FastAPI service (the only thing that loads the model at run time)
│   ├── app/                 routers, services, inference, db, i18n (EN/HI/KN/MR)
│   ├── models/              hand-over folder filled by ml/scripts/06 (model.pt, meta, reports)
│   └── tests/
├── frontend/                ── React + Vite dashboard (talks to the backend over /api only)
│   └── src/pages/           Dashboard · Live Detect · Farmer's Phone · Village Circle · Tap-to-Teach · Model Lab
├── data/                    generated: external/ (COCO extras), processed/ (clean train/val/test)
└── artifacts/               generated: trained models, probabilities, reports, Grad-CAM gallery
```

## Setup from scratch (after `git clone`)

**You need:** Git, Python 3.11+, Node.js 18+. A GPU is only needed if you re-train; running the app works on CPU.

```bash
# 1. get the code
git clone <your-repo-url> wildguard && cd wildguard

# 2. backend  (Terminal 1)
python -m venv .venv
.venv\Scripts\Activate.ps1       # Windows PowerShell
# macOS/Linux: source .venv/bin/activate
pip install -r backend/requirements.txt
Copy-Item backend\.env.example backend\.env
# Image retention is off by default; set WILDGUARD_STORE_IMAGES=true only with consent.
cd backend
uvicorn app.main:app --port 8000           # API docs: http://localhost:8000/docs

# 3. frontend (Terminal 2)
cd frontend
Copy-Item .env.example .env                 # points the dev server at the backend
npm install
npm run dev                                # open http://localhost:5173
```

The trained model is included (`backend/models/model.pt`), so no training is needed to run the app.
First start creates a local SQLite database with 5 demo farms in `backend/data/`.

**Try it:** open **Live Detect**, pick a farm, drop an animal photo. Watch the alert arrive in **Farmer's Phone**, tap *Wrong* on a RED alert to see the Tap-to-Teach safety guard, and open **Model Lab** for the evidence.

**Pilot Operations:** check simulated camera heartbeats, manage per-farm image consent, acknowledge/resolve incidents, and review historical alert/sighting activity by farm and month. Uncertain predictions are flagged for human verification without lowering the alert tier. The app shell works offline, and manually entered sightings queue locally until the connection returns.

Hardware heartbeats are simulated; SMS/WhatsApp are previews, not live integrations. Telegram can be enabled separately. Historical activity is not a wildlife forecast. Keep the unauthenticated API on localhost or a trusted private network; add authentication and HTTPS before internet exposure.

**Not in git (by design):** the photo album `ANIMALS/`, generated `data/`, and large training outputs in `artifacts/`. To re-train you must put the album back at `ANIMALS/Animals/` and follow the steps below.

**Troubleshooting**
- *"Cannot reach the backend"* banner in the app → backend not running, or `VITE_BACKEND_URL` in `frontend/.env` is wrong.
- Port 8000 busy → run uvicorn with `--port 8001` and set `VITE_BACKEND_URL=http://127.0.0.1:8001` (restart `npm run dev`).
- Slow first request → the model is loading; later requests are fast. Without a GPU, a prediction takes about 1 s.
- Optional real Telegram delivery: set `TELEGRAM_BOT_TOKEN` in `backend/.env` and a farm's `telegram_chat_id`. Without it, messages show in the simulated phone.
- Failed Telegram sends are shown in **Farmer's Phone** and can be retried after fixing the configuration.
- Images are not stored by default. To retain alert and sighting images for an explicitly consented pilot, set `WILDGUARD_STORE_IMAGES=true`. Generated media older than `WILDGUARD_IMAGE_RETENTION_DAYS` (30 by default) is removed at backend startup and cleared from database references.

The shared token is a lightweight control for a supervised pilot, not user accounts or per-farm authorization. Keep the service on a trusted network; use HTTPS and a stronger identity/access system before exposing it beyond that network.

## Smart deterrent simulator

Upload an image in **Live Detect**, then open its recommendation in **Pilot Operations**. A clear deer or hare detection can suggest a simulated sprinkler pulse. A clear bird detection can suggest a simulated speaker, with a separate test voice preview in the browser. Confirm crop-raiding birds or the detected animal and a clear area before starting. Snakes and other high-risk detections use remote warnings. Uncertain detections never start a simulation.

Each farm uses an enabled demo controller with a recent heartbeat. Recommendations expire after 90 seconds, simulated speaker and sprinkler runs last up to three and five seconds respectively, and there is a one-minute cooldown per farm after a run. Operators can skip or stop a simulation. A new detection supersedes earlier pending or running actions for the same farm. Pilot Operations shows the resulting audit history. No hardware commands are sent.

### Browser tests

From the repository root, install frontend dependencies with `npm ci --prefix frontend` and install `pytest` and `playwright` in the backend Python environment. Run `python -m playwright install chromium`, or set `CHROMIUM_PATH` to an existing Chromium executable. From `backend/`, run `python -m pytest -q e2e`. The tests start their own local servers and temporary database.

## Re-running the ML pipeline

```bash
cd ml && pip install -r requirements.txt
python scripts/01_fetch_extra_data.py          # person / empty-scene / bear photos from COCO
python scripts/02_clean_and_split.py           # dedupe, split, augment, build field-condition test sets
python scripts/03_train_benchmark.py --epochs 10
python scripts/04_tune_alerts.py --model <winner>
python scripts/05_explain_and_export.py --model <winner>
python scripts/07_simulate_tap_to_teach.py --model <winner>
python scripts/06_package_for_backend.py --model <winner>
```

## API at a glance

| Endpoint | Purpose |
|---|---|
| `POST /api/predict` (image, farm_id) | species, tier, colour, Grad-CAM box, localised message; creates the alert |
| `GET /api/alerts`, `POST /api/alerts/{id}/ack` | alert history, response-time tracking |
| `POST /api/alerts/{id}/feedback` | Tap-to-Teach (with Tier-3 safety guard) |
| `GET /api/feedback`, `POST /api/feedback/{id}/review`, `GET /api/feedback/export` | expert review queue, retraining export |
| `GET /api/outbox` | messages "sent" to farmers (WhatsApp/Telegram style) |
| `POST /api/outbox/{id}/retry` | retry a failed Telegram delivery |
| `GET /api/circles/{id}/summary`, `POST /api/sightings` | Village Alert Circle |
| `GET /api/stats`, `GET /api/reports` | dashboard numbers, ML evidence |

## Tests

```bash
Set-Location backend
python -m pytest -q tests
```
