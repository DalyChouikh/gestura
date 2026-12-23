# Running and changing Gestura

## From source

Windows 10/11, Python 3.12 or newer and a webcam.

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
pip install -e . --no-deps
gestura
```

On the first start from source, Gestura downloads Google's hand model (7.8 MB) and checks it against a pinned SHA-256 before every use. The packaged app brings the model along.

```powershell
python -m gestura --camera 1           # use another webcam
python -m gestura --benchmark 10       # measure FPS and latency for 10 s, print JSON
python -m gestura --self-test pictures # start without a camera and write pictures of the windows
```

Settings and logs live in `%LOCALAPPDATA%\Gestura\`. `settings.json` keeps only what differs from the defaults in `src/gestura/core/settings.py`, where every setting is explained. Some that the app doesn't show, for its `control` section:

- `pinch_on` / `pinch_off`: thumb-to-fingertip distance, in palm lengths, that starts and ends a click;
- `drag_start`: how far a pinched hand moves before a click becomes a drag;
- `precision`: how much the cursor slows down with a slow hand (1 is not at all);
- `region_*`: the part of the image that stands for the whole screen;
- `swipe_notches`: how far a flick turns the wheel, when it scrolls instead of turning the page;
- `swipe_rule`: `stroke` (the model and the movement decide together) or `model` (the first rule, the model alone);
- `hotkey`: the global shortcut.

A file with bad or unknown values falls back to defaults, field by field, with a warning in the log.

## Architecture

Dependencies only point inwards, and only `bootstrap.py` knows which concrete adapters are used.

```
src/gestura/
  domain/          Hand model, scale-invariant features, poses, filters, ports. NumPy only.
  application/     Tracking engine, pinches, scrolling, mouse and gesture control (state machine), swipes, session.
  infrastructure/  Adapters: camera, MediaPipe, the trained models in NumPy, Windows SendInput, the gliding pointer.
  core/            Settings (typed, validated, saved atomically), paths, logging, performance meters.
  ui/              Qt Quick interface: backend.py and status.py are what the QML in qml/ binds to.
  bootstrap.py     Composition root.
```

- **The camera never waits for the window.** Capture and recognition run on their own thread, and send a new frame only once the window has taken the last one.
- **The cursor doesn't move at the camera's rate.** `SmoothPointer` glides at 144 steps a second towards the hand's last known point, so 30 frames a second don't show as steps.
- **The application layer has no camera, window or mouse in it.** The tests drive it with drawn hands and fake pointers.
- **Buttons are always released** when control sleeps, is switched off, or tracking stops.
- **Glass.** `GlassStage` keeps a sharp and a blurred picture of what lies behind; `glass.frag` bends them at the rim by Snell's law. After changing a shader, run `python tools/build_shaders.py` and commit the `.qsb` files.
- **Qt draws from the main thread** (`ui/app.py`, `prepare`): items painted in Python can deadlock with a render thread.

## Checks

```powershell
pip install -r requirements-dev.txt
pytest
ruff check .
ruff format .
mypy
pip-audit      # known vulnerabilities in the environment
```

GitHub runs them on Windows for every push, and builds the packaged app.

## Releasing

1. Write the version's section in [CHANGELOG.md](../CHANGELOG.md) and set `__version__` in `src/gestura/__init__.py`.
2. Merge into `main`, then push a tag with the same number: `git tag v1.0.0` and `git push origin v1.0.0`.

GitHub then builds the setup and the zip, starts the packaged app to check that nothing is missing, and publishes both with their checksums, a proof of where they were built, and the changelog's section as the text. A tag with a hyphen (`v1.1.0-beta`) becomes a pre-release. To build the same on your own machine:

```powershell
pip install -r requirements-build.txt
python installer/build.py --package    # the setup needs Inno Setup 6
```

## Measuring with real hands

```powershell
python tools/capture.py                  # guided 2-minute recording of hand landmarks (no images saved)
python tools/capture.py --script sleep   # 1 minute: fist against pinches and normal use
python tools/analyze_capture.py          # tracking quality, jitter, pinch distances, replayed clicks, filters
```

## Training the gesture models

Recording takes about 10 minutes a person, at their own pace, and keeps landmarks only ([DATASET.md](DATASET.md)):

```powershell
python tools/record_gestures.py --participant P1
```

List the recordings in [dataset/recordings.toml](../dataset/recordings.toml), build the dataset, and run [notebooks/train_gestures.ipynb](../notebooks/train_gestures.ipynb) on Kaggle or Colab with that file:

```powershell
python tools/build_dataset.py    # -> %LOCALAPPDATA%\Gestura\datasets\gestura-<date>.npz
```

Then test the models on recordings they never saw (the `[[test]]` entries), the way the app runs them, with either swipe rule:

```powershell
python tools/evaluate_models.py --models D:/Downloads
python tools/evaluate_models.py --models D:/Downloads --rule model
```

## Pictures

```powershell
python tools/build_icon.py                          # the app's icon
python tools/draw_hands.py                          # the README's hands
python tools/make_demo.py demo.mp4 --size 1920x1080 # the demo film (needs ffmpeg)
python tools/make_trailer.py --help                  # the trailer: its three steps are at the top of the file
```
