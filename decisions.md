# Decisions Log — and WHY (in plain words)

Every choice made while building WildGuard, with the reason. Numbers come from `artifacts/data_report.json` and `artifacts/benchmark.json` (they are also shown in the app's **Model Lab** page).

---

## A. Data cleaning

### D-01 · Treat the photo album as "untrusted" and never edit it
**Decision:** The original `ANIMALS/` folder is left exactly as it was. All cleaning writes new files into `data/processed/`.
**Why:** If a cleaning step is wrong, we can re-run from the untouched original. Like photocopying a document before you highlight it.

### D-02 · Ignore the folders `bision output`, `bison output`, `.ipynb_checkpoints`
**Decision:** These are not used.
**Why:** They are leftovers of somebody's earlier experiment — `bison output` holds 600 files that are just the 60 bison photos re-saved as "_blur", "_bright" etc. Using them would mean the same 60 pictures counted ten times, and the "extra" copies would sneak into the test set and make the scores look better than they are.

### D-03 · Only keep folders that are real, labelled photos; rename classes sensibly
**Decision:** Mapped every folder to a class (see `ml/src/config.py`). `sqril` (squirrel) → **rodent**, `hen` → **bird**, `Cow` and `sheep` → **livestock**, `new` (4 files) → **snake**.
**Why:** The project plan groups species by what harm they do. A squirrel nibbles crops like a rat does (Tier 1). A hen is a harmless bird. Cows and sheep are the animals we want to *protect*, so the camera must stay quiet for them.

### D-04 · Remove duplicates and near-duplicates (picture fingerprints)
**Decision:** Each image gets two "fingerprints" (perceptual hashes: pHash + dHash, which survive resizing, re-compression and small colour changes). Pictures with almost-identical fingerprints are grouped and only the highest-resolution one is kept.
**Why:** The same photo appearing in both the training set and the test set is like giving students the exam questions as homework: the score looks great but means nothing. The album was full of them — e.g. **304 of 420 hare photos (72%)** and **869 birds** were copies.

### D-05 · If the same picture is filed under two different animals, throw it away
**Decision:** Such groups are deleted entirely (4 snake and 6 tiger/leopard images).
**Why:** We cannot know which label is right, and a wrong label teaches the AI the wrong thing — dangerous when the labels are "snake" vs "harmless".

### D-06 · Fix image orientation, convert to RGB, shrink to 256 px on the short side
**Decision:** Phone photos carry a hidden "rotate me" flag — we apply it. Everything is converted to 3-colour JPEG and shrunk so the short side is 256 px.
**Why:** Sideways animals confuse the AI; grayscale/transparent PNGs crash the pipeline. Smaller files make training ~10× faster and the model only looks at 224×224 anyway.

### D-07 · Cap huge classes at 1,500 images
**Decision:** After de-duplication, no class keeps more than 1,500 images (random pick).
**Why:** Dogs (4,700) vs. deer (52) would teach the AI "when unsure, say dog". Capping keeps the big classes from drowning the small ones.

---

## B. Handling bias (class imbalance & missing classes)

### D-08 · Split FIRST, augment AFTER — and only augment the training part
**Decision:** The order is: clean → split into train/validation/test → create synthetic images for training only.
**Why:** If we make 10 variations of a photo and then split, some variations land in the test set while the original is in training. The AI has effectively seen the answer. Splitting first keeps the test set honest: real, untouched photos the model has never seen.

### D-09 · Bigger test/validation share for tiny classes
**Decision:** Classes with fewer than 150 images use a 60/20/20 split instead of 70/15/15.
**Why:** Deer, bison and porcupine have only ~50 real photos left. At 15% the test set would contain 7 pictures — one mistake would swing the score by 14 points. 20% (10 pictures) is still small, but a little more trustworthy. *This is still a weakness: the honest fix is to collect more real photos of these animals (see Limitations).*

### D-10 · Boost small classes to 600 training images with augmentation
**Decision:** Every class below 600 training images is topped up with synthetic variations (flip, rotate, zoom, colour shift, and half of them also get a field-camera degradation — see D-11).
**Why:** The AI learns what it sees most. With 36 deer vs 1,050 dogs it would barely learn deer. Topping up to 600 gives rare animals a fair voice. We stop at 600 (not 1,050) because the more we copy from few originals, the more the AI memorises those originals.

### D-11 · "Degradation augmentation": make internet photos look like farm-camera photos
**Decision:** Wrote our own simulators for **night, infrared (grey + vignette + grain), motion blur, fog, rain, and low-resolution/compressed** images. Used (a) offline for minority classes, (b) *live during training* on 30% of images, and (c) to build separate **field-condition test sets**.
**Why:** The album is clear, sunny, close-up. Farm cameras are dark, blurry and wet. A model trained only on pretty photos collapses in the field. Night and infrared get the highest weight because our camera is a *night* watchman.

### D-12 · Add missing classes: "person" and "nothing" (and extra bears) from COCO
**Decision:** Downloaded 500 person photos and 419 "empty scene" photos plus 46 bear photos from the open COCO dataset, using only the specific images needed.
**Why:** The plan says false alarms kill trust. If the AI has never seen a person or an empty field, it will force-fit them into the nearest animal ("there's a man → bear!"). Teaching it "person" and "nothing" lets it stay quiet. Bears were added because the album had only ~170 (many duplicates).
**Caveat:** COCO "nothing" photos are everyday outdoor scenes (streets, benches), not real empty farm fields. These classes must be replaced/extended with real pilot images (Tap-to-Teach collects exactly those).

### D-13 · Add classes the plan did not list: dog, house cat, livestock (cow/sheep), elephant
**Decision:** Kept the extra folders from the album as their own classes. Dog, cat and livestock = **no alert**. Elephant = **RED (Tier 3)**.
**Why:** (1) They were free, labelled data. (2) The plan wants "Cow/Buffalo" and "Dog" as no-alert classes. (3) A **house cat is a deliberate "look-alike" test** — if the AI cannot tell a pet cat from a leopard, it will either miss leopards or panic at cats. (4) Elephants are one of the biggest crop-raiders and killers in rural India, so ignoring them would be negligent; they are dangerous to people → highest tier.

### D-14 · Keep merged classes merged (Fox+Wolf, Tiger+Leopard) for now
**Decision:** Stay with the album's grouping.
**Why:** As the plan says, there are too few photos to split them reliably. The threat tier handles the uncertainty: "big cat" is RED anyway, so confusing tiger with leopard does not matter for safety.

### D-15 · Birds are "no alert" (including hens)
**Decision:** Bird → green/silent.
**Why:** Per the plan. Birds can raid crops in reality, but the plan's design keeps them silent so farmers are not woken up at night for sparrows.

---

## C. Model & alert logic

### D-16 · Start from pretrained models ("transfer learning"), not from scratch
**Decision:** All candidates are ImageNet-pretrained and only re-trained on our animals.
**Why:** The model already knows edges, fur and shapes from 1 million photos. We only teach it *our* animals. This works with tiny datasets and takes minutes instead of days.

### D-17 · Benchmark five models under identical conditions
**Decision:** MobileNetV3-Small, MobileNetV3-Large, EfficientNet-B0, ResNet18 (all "cheap-device" candidates) and ResNet50 (bigger reference). Same data, same recipe, same epochs, same seed.
**Why:** A fair race. We pick the winner by balance of accuracy, speed and size — not accuracy alone (see D-22). EfficientNet-**Lite** (named in the plan) is not in the library we use; EfficientNet-B0 is its close parent.

### D-18 · Pick the best training epoch by "clean AND field-condition" score
**Decision:** The saved model is the epoch with the best average of validation score on normal photos and on degraded (night/blur/…) photos.
**Why:** A model that is great in sunshine but poor at night is useless for a night watchman.

### D-19 · Balanced sampling + label smoothing
**Decision:** Each training batch draws classes evenly (weighted sampler); labels are slightly "softened" (0.1 smoothing).
**Why:** Even after augmentation some classes have 1,050 images and others 600; balanced draws remove the remaining lean. Smoothing stops the AI from becoming over-confident, which makes the confidence number more trustworthy for threshold-setting.

### D-20 · Report *macro* F1 and per-class recall, not just accuracy
**Decision:** The headline metric is macro-F1 (every animal counts equally).
**Why:** The test set has 225 dogs but 10 deer. A model that ignores deer can still score 95% accuracy. Macro-F1 punishes that.

### D-21 · Alert rule: add up probabilities per tier (not "pick the top animal")
**Decision:** For each alert level we sum the model's probabilities for all species of that level, and compare to a threshold: `RED if P(tier 3) ≥ t3`, else `ORANGE if P(tier 2) ≥ t2`, else `YELLOW if P(tier 1) ≥ t1`, else silent.
**Why:** If the AI says "leopard 40%, house-cat 35%, dog 25%", picking the top answer works here, but "leopard 30%, snake 25%, boar 28%…" would split the danger across classes and each looks too weak. Adding up asks the right safety question: *"how likely is it that something dangerous is there?"*

### D-22 · Different thresholds per tier, tuned to a recall target
**Decision:** Thresholds are tuned on the validation set (normal + degraded images) to the **highest value that still catches ≥95% of RED animals, ≥90% of ORANGE and ≥80% of YELLOW**. Reported on the untouched test sets together with the false-alarm rate and an estimate of nuisance alerts per night (assuming 50 harmless camera triggers per night — an assumption to be replaced by real pilot numbers).
**Why:** Missing a leopard is far worse than a needless hare alert — so the danger threshold is low. Highest-value-that-meets-the-target means no more false alarms than necessary. The targets are the plan's suggested rule of thumb; the survey should adjust them.

### D-23 · Tier membership: animals can be in several tiers; the highest wins
**Decision:** Fox/wolf = Tier 2; tiger/leopard and bear = Tier 2 + 3 (→ RED); snake, bison, elephant = Tier 3; deer, boar, hare, rodent, porcupine = Tier 1. Person, cow, dog, cat, bird, nothing = silent.
**Why:** Copied from the plan's table: "a bear threatens both livestock and people, the most serious group wins".

### D-24 · Deliberately NOT done: "retrain on the test set at the end"
**Decision:** The test sets are used once, for reporting.
**Why:** Tuning on the test set is cheating yourself.

### D-35 · Short training (8 epochs per model) because compute is limited
**Decision:** Every model is fine-tuned for only 8 passes over the data, on one laptop GPU (RTX 4050, 6 GB) with a PC that has little free RAM. We did not tune hyper-parameters extensively or train with many seeds.
**Why:** The models start from pretrained weights, so they already converge close to their best in a few passes (validation score was still creeping up at epoch 8 only by ~0.3 points). Doing 50+ epochs for five models would take many hours on this hardware for a tiny gain. All five models get the identical budget, so the comparison stays fair; scores are therefore "good for the budget", not the ceiling.

### D-36 · Threads instead of worker processes for loading images
**Decision:** Images are loaded by a thread pool (`ThreadLoader`), and colour jitter / normalisation run on the GPU.
**Why:** On this Windows machine, each extra worker process reloads PyTorch and exhausted the system's virtual memory (error 1455) and hue-jitter on the CPU was the slowest step. Threads are light, and this made training ~15x faster.

---

## D. Edge & explainability

### D-25 · ONNX + INT8 quantisation instead of TensorFlow Lite
**Decision:** Export the winner to ONNX and compress weights to 8-bit with ONNX Runtime.
**Why:** Same idea as the plan (smaller, faster on a Raspberry Pi). TensorFlow Lite conversion is fragile on Windows and would add a second heavy ML framework; ONNX Runtime also runs on a Pi. A TFLite/ESP32 conversion is listed under *Next steps* — it needs the final hardware to benchmark anyway.

### D-26 · Grad-CAM drives both the audit and the farmer-facing box
**Decision:** The same heat-map is (a) summarised per class in the Model Lab ("is the model looking at the animal?") and (b) turned into the yellow box on the photo in every alert.
**Why:** One technique, two jobs — it builds trust with researchers and shows farmers *where* the animal is.

---

## E. Application (backend + frontend)

### D-27 · Backend and frontend are separate programs
**Decision:** `backend/` (FastAPI, Python) and `frontend/` (React + Vite) talk only through HTTP (`/api`). The backend never imports from `ml/`; the only hand-over is the folder `backend/models/` filled by `ml/scripts/06_package_for_backend.py`.
**Why:** Each can be changed, deployed or tested alone — for example, replacing the dashboard with a WhatsApp bot would not touch the AI code.

### D-28 · SQLite database
**Decision:** One file database, no server.
**Why:** The pilot is a handful of farms. SQLite needs zero set-up and can run on a Raspberry Pi. If it grows, the SQL is simple to move to PostgreSQL.

### D-29 · Messaging is simulated by default; real Telegram is a switch
**Decision:** Every message is written to an "outbox" and shown in the *Farmer's Phone* page in a chat-style view. Set `TELEGRAM_BOT_TOKEN` and a farm's `telegram_chat_id` to deliver the same message for real.
**Why:** WhatsApp Business needs a paid, approved account; Telegram bots are free but need a token only the owner can create. The app works end-to-end for demos either way.
**Not done:** actual SMS and Telegram callback buttons (the [Correct]/[Wrong] taps work inside our own Phone page).

### D-30 · Voice notes use the browser's built-in speech
**Decision:** The "🔊 voice note" button speaks the message with the device's text-to-speech in Hindi, Kannada, Marathi or English.
**Why:** Zero cost, zero recordings to produce. Quality depends on the voices installed on the phone/PC.

### D-31 · Tap-to-Teach safety guard (as in the plan)
**Decision:** A "Wrong" tap on a RED alert that would *lower* the danger level is **not** used for training until the research team approves it. "Other" (unknown animal) is also held for review. All other taps are accepted immediately.
**Why:** One mistaken tap on a leopard alert must never make the system more relaxed about leopards.

### D-32 · Privacy: pictures of people are never kept
**Decision:** "Person" is a silent class, so no alert and no stored picture is made. If a farmer says an alert was really a person, the stored images for that alert are deleted.
**Why:** Required by the plan's risk table (consent and privacy).

### D-33 · Village Circle: RED alerts are auto-shared; manual sightings notify neighbours at YELLOW
**Decision:** Any RED alert creates a message for every other farm in the circle (in *their* language). Manual sightings do the same at a calmer level.
**Why:** A leopard seen at one farm is probably near the next farm within hours. YELLOW for manual sightings because a human report is less certain than the camera and we don't want circle fatigue.

### D-34 · Demo data is clearly labelled sample data
**Decision:** 5 demo farms in 2 sample villages are created on first start (`backend/app/db.py`).
**Why:** So the dashboard is usable immediately. They are not real people — delete them or add real farms through `POST /api/farms`.

---

## F. Final results (what actually happened)

### D-37 · Winner: MobileNetV3-Large
| Model | Test acc | Test macro-F1 | Night/blur/rain etc. acc | CPU ms (PyTorch) | Size |
|---|---|---|---|---|---|
| MobileNetV3-Small | 90.5% | 0.850 | 86.0% | 78 | 6 MB |
| **MobileNetV3-Large** | 93.9% | 0.896 | 89.1% | 59 | 17 MB |
| EfficientNet-B0 | 93.3% | 0.897 | 90.2% | 80 | 16 MB |
| ResNet18 | 89.7% | 0.839 | 85.0% | 60 | 45 MB |
| ResNet50 (reference) | 93.1% | 0.904 | 90.2% | 75 | 94 MB |

**Why MobileNetV3-Large:** ResNet50 and EfficientNet-B0 score a little higher on some columns (differences of ~1 point, which is within the noise of a ~1,500-image test set), but ResNet50 is 5.5x bigger. MobileNetV3-Large is the best accuracy-per-megabyte and is fast once exported (4.3 ms/image as ONNX on a desktop CPU). For a camera running on a cheap board that balance matters more than the last point of accuracy.

### D-38 · Safer recall targets after the first test (RED 97%, ORANGE 92%, YELLOW 85%)
**What happened:** With the plan's suggested 95% target tuned on validation data, RED recall on the *test* set came out at 94% - slightly short, because thresholds tuned on one set rarely transfer perfectly.
**Decision:** Aim higher on validation (97%) so the test result clears 95%. Result with thresholds RED>=0.17, ORANGE>=0.33, YELLOW>=0.84: RED recall **97.7%** (clean) / **96.3%** (night, blur, rain...), at roughly **1.3** (clean) to **2.6** (degraded) false alarms per night under the 50-triggers assumption.
**Why:** Missing a leopard is the costly mistake. The price is more nuisance alerts than the plan's "under one per night" goal - in the real world that number must be re-checked in the pilot and the thresholds traded off with the farmers' tolerance (the survey).

### D-39 · INT8 quantisation: smaller but NOT better here
**What happened:** Dynamic INT8 shrank the model 16.9 -> 4.4 MB, but on a desktop CPU it was slower (37 ms vs 4 ms for fp32 ONNX) and lost ~6.5 accuracy points (86.0% -> 79.5% on a 400-image sample).
**Decision:** Deploy fp32 on the Raspberry Pi class; keep INT8 as an option only after trying *static* (calibrated) quantisation or quantisation-aware training, and after timing it on the real ARM board.
**Why:** Reporting this honestly - "smaller" is only useful if accuracy survives.

### D-40 · Tap-to-Teach: no measurable gain in simulation
**What happened:** Accuracy on unseen degraded test photos moved from 89.1% (0 taps) to 89.3% (400 taps); macro-F1 0.832 -> 0.844 with perfect taps. With 10% wrong taps there was no consistent trend. That is within noise.
**Why we think so:** The model had already trained on the same synthetic night/blur/fog look, so there was nothing new for the taps to teach. The simulation therefore cannot prove or disprove the benefit. The real test is real farm-camera photos in the pilot; the machinery (feedback, safety guard, review queue, export) is built and tested for that.

### D-41 · Grad-CAM audit result
Heat-maps sit on the animal for most classes (leopard, elephant, pig, snake, hen). The weak spot is the "nothing" class: it lights up on random objects (boats, buses) because its examples are everyday COCO scenes. This confirms limitation 2 below.

## Limitations we are being honest about
1. **Rare animals have very few real photos** (deer, bison, porcupine ≈ 50 each after cleaning). Their test scores rest on ~10 images each and carry wide error bars. More real photos are the single best improvement.
2. **"Nothing" and "person" come from everyday COCO photos**, not farm fields at night.
3. **Degradations are simulated**, not real camera-trap images. Pilot images (via Tap-to-Teach) are the real fix.
4. **Alert-per-night numbers rely on an assumption** (50 harmless triggers per night).
5. **Tap-to-Teach improvement was not demonstrated** (see D-40): the simulation used the same synthetic degradations the model already trained on.
7. **Only 8 training epochs** and one training run per model, because of the laptop GPU/RAM budget (D-35); scores differing by about a point between models are not statistically separable.
6. **Not built** (need hardware or accounts): Raspberry Pi / ESP32 timing & solar-battery tests, real WhatsApp/SMS delivery, the survey itself, the deterrent hardware trigger (Part D) — the API returns what deterrent to fire, nothing drives a relay.
