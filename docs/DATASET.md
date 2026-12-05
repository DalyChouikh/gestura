# Gestura gesture dataset

The data used to train Gestura's gesture models (milestone 3). It is recorded by us with `tools/record_gestures.py`.

## Privacy

- **Hand points only.** Only the 21 hand landmarks per frame are saved (image and world coordinates), with the left/right label and the model's confidence. No image or video is ever stored.
- **No names.** Participants are identified by a short code such as `P1`, never by name.
- **Not in the repository.** Recordings stay in `%LOCALAPPDATA%\Gestura\recordings\` until we decide to share them for training.

## Gestures

**Poses** are recognised from a single frame. Each one is recorded three times, while the hand moves around the image, comes closer and farther, and tilts and turns.

| Label | How to make it | Planned use |
|---|---|---|
| `open_palm` | Fingers spread, palm to the camera | Wake mouse control |
| `fist` | All fingers closed, thumb folded over them | Sleep, mute (media mode) |
| `point` | Only the index finger up, other fingers folded | Pointing (launcher) |
| `two_fingers` | V sign: index and middle up and apart, others folded | Scroll mode |
| `pinch_index` | Thumb touching the index fingertip | Left click, drag |
| `pinch_middle` | Thumb touching the middle fingertip | Right click |
| `thumbs_up` | Fist, thumb pointing to the ceiling | Volume up |
| `thumbs_down` | Fist, thumb pointing to the floor | Volume down |
| `relaxed` | Loose hand, none of the above | "Nothing": keeps normal hand use from triggering actions |

**Motions** are recognised from a sequence of frames, about 1 s.

| Label | How it is recorded |
|---|---|
| `swipe_left`, `swipe_right`, `swipe_up`, `swipe_down` | 8 cued swipes per direction, with an open hand. Each cue waits until the hand is visible and still, then the swipe window lasts 2 s (the first session showed swipes ending up to 1.4 s after the cue, too close to the old 1.5 s window). Directions are the user's own: "left" is towards the user's left. |
| `idle` | The 1 s of holding still before each cued swipe, recorded once the hand is still |
| `no_swipe` | 2 × 10 s of moving without swiping: moving like the mouse, pinching, turning, resting |

The recording itself lasts about 5.5 minutes: 3.2 for poses (`--part poses`) and 2.2 for motions (`--part motions`), plus the pauses the user takes. Use the hand set as the mouse hand in Gestura.

## Recording

```powershell
python tools/record_gestures.py --participant P1
python tools/record_gestures.py --participant P2 --part poses
```

The session is self-paced, because the first one (fixed timing) was too fast: some segments held the wrong pose and some swipes were cut off.

- **Space** starts each new gesture. Its instruction stays on screen until then, followed by a 3-2-1 countdown.
- The three variations of a pose follow each other with a 3 s countdown ("Same pose, now ...").
- After each swipe, the hand goes back to the start. The next swipe waits until the hand is visible and still for 0.5 s, records 1 s of `idle`, then shows the cue and an arrow. If the hand moves more than 5% of the image during that second, the `idle` segment is dropped and recorded again, so `idle` never contains the return movement.
- **R** redoes the current segment: its frames are dropped and it starts again after a countdown.
- **Esc** stops early. Finished segments are kept and the unfinished one is dropped.
- A red "Hand not visible" warning appears whenever the hand is lost during a segment.
- At the end, the tool prints the frame count per label and warns when the hand was often lost.

## File format (`format: 1`)

One compressed NumPy archive (`.npz`) per session. `N` is the number of frames.

| Array | Shape, type | Meaning |
|---|---|---|
| `t_ms` | (N,) int64 | Frame time in milliseconds |
| `segment` | (N,) int16 | Index into `meta.segments`. `-1` for the pauses between segments, which must not be used for training |
| `image` | (N, 21, 3) float32 | Image landmarks. x and y in 0..1 of the (mirrored) image; z is depth relative to the wrist, in the scale of x. NaN when no hand was found |
| `world` | (N, 21, 3) float32 | World landmarks in metres. NaN when no hand was found |
| `handedness` | (N,) str | `Left`, `Right`, or empty when no hand. This is the user's real hand. When both hands are visible, the mouse hand is kept |
| `score` | (N,) float32 | Handedness confidence |
| `n_hands` | (N,) int8 | Number of hands detected in the frame |
| `meta` | JSON string | See below |

`meta` holds:
- `format` and `version`: the file format and the Gestura version;
- `created` and `complete`: when it was recorded, and false if stopped with Esc;
- `participant` and `part`;
- `frame_size` (width, height) and `screen_size`;
- `settings`: every setting at the time, including whether the image was mirrored and which hand is the mouse hand;
- `segments`: a list of `{name, label, kind, seconds, instruction}`. `kind` is `pose` or `motion`.

Reading a recording in Python:

```python
from gestura.infrastructure.recordings import Recording
rec = Recording.load(path)
fist_frames = rec.image[rec.label_mask("fist") & rec.found()]
```

Without Gestura installed, `np.load(path)` and `json.loads(str(z["meta"]))` are enough.

## Building the training dataset

```powershell
python tools/build_dataset.py
```

- **Which recordings.** Only those listed in `dataset/recordings.toml` are used, and from each only the kinds of segment listed (`pose`, `motion`). A flawed session can't slip in, and the file records exactly which data each model was trained on.
- **Model inputs.** They are computed by `gestura.domain.features`, the same code the app uses live:
  - all coordinates are as the user sees the preview (x flipped when the camera image is not mirrored);
  - distances are in palm lengths, in true image proportions.
- **Pose samples.** Every frame with a hand in a pose segment: 63 values, the 21 points relative to the wrist. A left hand is mirrored to look like a right hand. The hand's tilt is kept, because it is what tells thumbs up from thumbs down.
- **Motion samples.** Windows of 0.8 s, resampled to 24 evenly spaced frames, relative to the wrist's mean position over the window. When the hand is missing in more than 25% of a window, the window isn't used, in training or live.
  - **Swipe windows** hold the whole swipe and none of the hand coming back, which starts inside the 2 s swipe segment. Each window ends after the hand covered 90% of the swipe's distance, and before it came back under 90%. It also starts before the swipe began (10% of the distance).
  - **`none` windows** are taken every 0.1 s inside `idle`, `no_swipe` and pose segments (hands moving without swiping), and never cross a segment boundary.
  - Swipes that moved less than 0.08 of the image, or where the hand was out of view too long, are listed in the output rather than used.
- **Groups.** Each sample keeps a group `<participant>/<segment>`, so evaluation can hold out whole segments or whole people. Frames of one segment are nearly identical, so splitting them would inflate the scores.

Output, one `.npz` in `%LOCALAPPDATA%\Gestura\datasets\`:

| Array | Shape, type | Meaning |
|---|---|---|
| `pose_x` | (P, 63) float32 | Pose inputs |
| `pose_y` | (P,) int16 | Index into `meta.pose_classes` |
| `pose_group` | (P,) str | `<participant>/<segment>` |
| `motion_x` | (M, 24, 63) float32 | Motion inputs |
| `motion_y` | (M,) int16 | Index into `meta.motion_classes` (`none` first) |
| `motion_group` | (M,) str | `<participant>/<segment>` |
| `meta` | JSON string | Format, creation time, features version, window settings, class names, sources (file, SHA-256, participant, kinds used), swipes left out |

The notebook `notebooks/train_gestures.ipynb` trains on it (Kaggle or Colab). For each model it saves:
- `gestura_<kind>.npz`, what the app runs with NumPy: the layer list, the weights, and a self-check (real samples with Keras's outputs for them). The app refuses a model whose outputs on those samples differ from Keras's;
- `gestura_<kind>.keras` and `.tflite`, for further work and reference.

`gestura_models.json` holds the classes, settings and cross-validated scores of both models.

## Earlier tuning captures

Made with `tools/capture.py`. They use the same layout, but call segments "phases": a `phase` array and `meta.phases`, without `label` or `kind`. `Recording.load` reads them too. They were used to tune the mouse and the fist rule (see DIFFICULTIES.md), not to train.
