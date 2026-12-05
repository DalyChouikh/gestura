# Gestura

**Control your Windows PC with hand gestures, using only a webcam.**
Computer Vision project · ING-A3-04 · Mohamed Ali CHOUIKH & Younes CHOUIKH

> **Status: milestone 1 of 7 — live hand tracking.** Gestures and PC actions come next. See [docs/SPEC.md](docs/SPEC.md).

Everything runs on your computer. No image is saved or sent anywhere.

## What works today

- A live webcam preview with the 21-point hand skeleton. Each hand has its own colour and a label: left or right, and how confident the model is.
- Live numbers for frame rate, model latency, number of hands found and confidence.
- Settings for camera index, 1 or 2 hands, and mirror view. They are saved automatically and applied instantly.
- A headless benchmark mode to measure performance.

**Measured on our test laptop** (4-core CPU, no GPU, 640×480 webcam, no hand in view, 10 s per run):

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

Settings and logs live in `%LOCALAPPDATA%\Gestura\`.

## Architecture

Clean architecture: dependencies only point inwards, and only `bootstrap.py` knows which concrete adapters are used.

```
src/gestura/
  domain/          Hand model (21 landmarks, bones) and ports: FrameSource, HandTracker. NumPy only.
  application/     TrackingEngine (camera -> RGB/mirror -> tracker -> result) and the benchmark use case.
  infrastructure/  Adapters: OpenCV camera, MediaPipe tracker, verified model download.
  core/            Settings (typed, validated, atomic save), paths, logging, performance meters.
  ui/              PySide6: main window, preview with vector skeleton overlay, background worker, theme.
  bootstrap.py     Composition root: wires the adapters to the engine.
```

Design notes:
- **Non-blocking UI.** Capture and inference run on a background `QThread`. The worker only sends a new frame once the window has painted the previous one, so lag can never pile up.
- **Fast hand tracking.** The landmarker runs in VIDEO mode. It follows the hand from frame to frame and only re-runs the palm detector when tracking is lost.
- **Testable core.** The engine depends on protocols, so the tests drive it with fake cameras and trackers.
- **Settings can't break startup.** A settings file with bad or unknown values falls back to defaults, field by field, with a warning.

## Development

```powershell
pip install -r requirements-dev.txt
pytest                 # unit tests + integration tests on the real model
ruff check src tests   # lint
ruff format src tests  # format
mypy                   # strict type checking
pip-audit              # known-vulnerability scan of the environment
```

## Credits

- [MediaPipe Hand Landmarker](https://ai.google.dev/edge/mediapipe/solutions/vision/hand_landmarker) (Google)
- [PySide6 / Qt for Python](https://doc.qt.io/qtforpython-6/)
- [OpenCV](https://opencv.org/)
- [NumPy](https://numpy.org/)
