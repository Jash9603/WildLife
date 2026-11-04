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

## Quick start (model already trained and packaged)

```bash
# 1. backend  (Python 3.11)
python -m venv .venv && .venv/Scripts/activate        # macOS/Linux: source .venv/bin/activate
pip install -r backend/requirements.txt
cd backend && uvicorn app.main:app --port 8000        # API docs: http://localhost:8000/docs

# 2. frontend (Node 18+) — in another terminal
cd frontend && npm install && npm run dev             # http://localhost:5173
```

Open the app → **Live Detect** → drop an animal photo. Watch the alert appear in **Farmer's Phone**, tap *Wrong* to see Tap-to-Teach, and check **Model Lab** for the evidence.

Configuration lives in `backend/.env` and `frontend/.env` (templates: `.env.example` next to each; the defaults already work for a local demo). To get real Telegram delivery, put your bot token in `TELEGRAM_BOT_TOKEN` and set a farm's `telegram_chat_id`; without them messages show as a simulated chat. `.env` is git-ignored — never commit real tokens.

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
| `GET /api/circles/{id}/summary`, `POST /api/sightings` | Village Alert Circle |
| `GET /api/stats`, `GET /api/reports` | dashboard numbers, ML evidence |

## Tests

```bash
cd backend && python -m pytest -q tests
```
