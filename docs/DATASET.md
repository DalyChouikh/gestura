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
| `fist` | Thumb folded over the fingers | Sleep, mute (media mode) |
| `point` | Only the index finger up | Pointing (launcher) |
| `two_fingers` | Index and middle up, V sign | Scroll mode |
| `pinch_index` | Thumb touching the index fingertip | Left click, drag |
| `pinch_middle` | Thumb touching the middle fingertip | Right click |
| `thumbs_up` | Thumb up, other fingers folded | Volume up |
| `thumbs_down` | Thumb down, other fingers folded | Volume down |
| `relaxed` | Loose hand, none of the above | "Nothing": keeps normal hand use from triggering actions |

**Motions** are recognised from a sequence of frames, about 1 s.

| Label | How it is recorded |
|---|---|
| `swipe_left`, `swipe_right`, `swipe_up`, `swipe_down` | 8 cued swipes per direction, with an open hand. Each swipe window is 1.5 s and starts when the cue appears. Directions are the user's own: "left" is towards the user's left. |
| `idle` | The 1 s of holding still before each cued swipe |
| `no_swipe` | 2 × 10 s of moving without swiping: moving like the mouse, pinching, turning, resting |

The whole session lasts about 5 minutes: 3 for poses (`--part poses`) and 2 for motions (`--part motions`). Use the hand set as the mouse hand in Gestura.

## Recording

```powershell
python tools/record_gestures.py --participant P1
python tools/record_gestures.py --participant P2 --part poses
```

- Before each step, the banner shows what comes next. A progress bar shows the time left.
- For swipes, a large cue and an arrow appear when it is time to move.
- **Esc** stops early. Finished segments are kept and the unfinished one is dropped.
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

## Earlier tuning captures

Made with `tools/capture.py`. They use the same layout, but call segments "phases": a `phase` array and `meta.phases`, without `label` or `kind`. `Recording.load` reads them too. They were used to tune the mouse and the fist rule (see DIFFICULTIES.md), not to train.
