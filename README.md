# Gestura

**Control your Windows PC with hand gestures, using only a webcam.**
Computer Vision project · ING-A3-04 · Mohamed Ali CHOUIKH & Younes CHOUIKH

> **Status: milestone 3 of 7 in progress — gesture dataset and models.** Mouse control works; scroll, media, launcher and custom gestures come next. See [docs/SPEC.md](docs/SPEC.md).

Everything runs on your computer. No image is saved or sent anywhere.

## What works today

### Mouse control
1. Press **Start**, then **Mouse off → on**. From any app you can also press the global hotkey **Ctrl+Alt+G**.
2. **Wake it:** hold an open palm (all five fingers spread) for about 1 second. The status panel on the preview shows the progress.
3. **Move:** move your whole hand. The cursor follows the centre of your knuckles (the ring in the preview), the part of the hand that stays steadiest while you pinch. Gestures are recognised anywhere in the camera view. For the cursor, the dashed rectangle is stretched to the whole screen. It sits on the side where a right hand naturally rests (mirrored for a left hand), so you reach every screen edge with small moves and your hand stays fully visible.
4. **Click:**

| Gesture | Action |
|---|---|
| Thumb + index pinch | Left click. Keep pinching and move to drag. Two quick pinches make a double click |
| Thumb + middle pinch | Right click |
| Fist held for 1 s | Back to sleep (a fist never clicks and freezes the cursor) |
| Hand out of view for 2.5 s | Back to sleep |
| Ctrl+Alt+G | Mouse control on/off at any time |

Only the hand chosen in **Mouse hand** (right by default) controls the mouse. The cursor is smoothed with the 1€ filter, so it stays steady when your hand is still. Windows doesn't let Gestura click inside apps running as administrator unless Gestura runs as administrator too.

### Hand tracking

- A live webcam preview with the 21-point hand skeleton. Each hand has its own colour and a label: left or right, and how confident the model is.
- Live numbers for frame rate, model latency, number of hands found and confidence.
- Settings for camera index, 1 or 2 hands, and mirror view. They are saved automatically and applied instantly.
- A headless benchmark mode to measure performance.

**Measured on our test laptop** (4-core CPU, no GPU, 640×480 webcam). With a hand in view, the app showed 30.7 fps and 9 ms model latency. Headless benchmark, no hand in view, 10 s per run:

| Camera API | Frame rate | Model latency (median / p95) |
|---|---|---|
| Media Foundation | 30.0 fps | 10.8 / 11.6 ms |
| DirectShow | 30.0 fps | 10.9 / 12.1 ms |

30 fps is the webcam's own limit. The model uses about a third of each frame's time budget.

## Install

Requires Windows 10/11, Python 3.12 or newer, and a webcam.

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
pip install -e . --no-deps
```

On first start, Gestura downloads Google's MediaPipe Hand Landmarker model (7.8 MB). It checks the file against a pinned SHA-256 hash before every use.

## Run

```powershell
gestura                                # open the app
python -m gestura --camera 1           # use another webcam
python -m gestura --benchmark 10       # measure FPS and latency for 10 s, print JSON
```

Settings and logs live in `%LOCALAPPDATA%\Gestura\`. Advanced mouse settings are in `settings.json`, in the `control` section. For example:
- `pinch_on` / `pinch_off`: thumb-to-fingertip distance, in palm lengths, that starts and ends a click;
- `click_rollback_s`: a click is placed where the cursor was just before your fingers started closing, looking back at most this long;
- `region_*`: the active rectangle, as fractions of the image;
- `smoothing_min_cutoff` / `smoothing_beta`: steadiness versus lag of the cursor;
- `wake_hold_s`, `sleep_hold_s` and `sleep_after_s`: timings;
- `hotkey`: the global shortcut.

## Architecture

Clean architecture: dependencies only point inwards, and only `bootstrap.py` knows which concrete adapters are used.

```
src/gestura/
  domain/          Hand model, scale-invariant features, poses, 1€ filter, hysteresis, ports. NumPy only.
  application/     TrackingEngine, MouseController (sleep/armed state machine), Session, benchmark.
  infrastructure/  Adapters: OpenCV camera, MediaPipe tracker, verified model download, Windows SendInput.
  core/            Settings (typed, validated, atomic save), paths, logging, performance meters.
  ui/              PySide6: main window, preview with vector overlays and HUD, worker thread, global hotkey.
  bootstrap.py     Composition root: wires the adapters to the engine.
```

Design notes:
- **Non-blocking UI.** Capture and inference run on a background `QThread`. The worker only sends a new frame once the window has painted the previous one, so lag can never pile up.
- **Fast hand tracking.** The landmarker runs in VIDEO mode. It follows the hand from frame to frame and only re-runs the palm detector when tracking is lost.
- **Testable core.** The engine depends on protocols, so the tests drive it with fake cameras and trackers.
- **No extra libraries for input.** Mouse input goes straight through the Windows `SendInput` API in absolute desktop coordinates, so it works the same at any display scaling. The global hotkey uses `RegisterHotKey`. Both are checked on real hardware.
- **No accidental clicks.** Pinches use hysteresis (different press and release thresholds), so a finger hovering near a threshold can't trigger a burst of clicks. The hand still moves a little while the fingers close, so when a click fires the cursor goes back to where it was just before the pinch began; after that it catches up with the hand only while the hand moves, so it never drifts on its own and double clicks stay in place. Any held button is always released when control sleeps, is switched off, or tracking stops.
- **Tuned on real data.** `tools/capture.py` records only hand landmarks while the user follows on-screen steps; `tools/analyze_capture.py` replays that recording through the real controller to count wanted and unwanted clicks and measure cursor steadiness for each candidate setting. The defaults come from those numbers (see docs/DIFFICULTIES.md).
- **Settings can't break startup.** A settings file with bad or unknown values falls back to defaults, field by field, with a warning.

## Development

```powershell
pip install -r requirements-dev.txt
pytest                 # unit tests + integration tests on the real model
ruff check src tests tools   # lint
ruff format src tests tools  # format
mypy                   # strict type checking
pip-audit              # known-vulnerability scan of the environment
```

Measuring and tuning with real hands:

```powershell
python tools/capture.py          # guided 2-minute recording of hand landmarks (no images saved)
python tools/capture.py --script sleep   # 1 minute: fist vs pinches and normal use
python tools/analyze_capture.py  # tracking quality, jitter, pinch distances, replayed clicks, filter trade-offs
```

Recording training data for the gesture models (about 8.5 minutes per person at their own pace: Space starts each gesture, R redoes, Esc stops; landmarks only, see [docs/DATASET.md](docs/DATASET.md)):

```powershell
python tools/record_gestures.py --participant P1
```

Training: list the recordings to use in [dataset/recordings.toml](dataset/recordings.toml), build the dataset, then run [notebooks/train_gestures.ipynb](notebooks/train_gestures.ipynb) on Kaggle or Colab with that file:

```powershell
python tools/build_dataset.py    # -> %LOCALAPPDATA%\Gestura\datasets\gestura-<date>.npz
```

Testing the trained models on recordings they never saw (the `[[test]]` entries), the way the app runs them:

```powershell
python tools/evaluate_models.py --models D:/Downloads
```

## Credits

- [MediaPipe Hand Landmarker](https://ai.google.dev/edge/mediapipe/solutions/vision/hand_landmarker) (Google)
- [PySide6 / Qt for Python](https://doc.qt.io/qtforpython-6/)
- [OpenCV](https://opencv.org/)
- [NumPy](https://numpy.org/)
