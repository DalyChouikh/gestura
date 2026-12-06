# Gestura — control your Windows PC with hand gestures

**Computer Vision project · ING-A3-04 · Mohamed Ali CHOUIKH & Younes CHOUIKH**
Status: topic approved by the teacher. Milestones 1 and 2 are done (see section 6).

## 1. Goal

Gestura uses a normal webcam to let anyone control their PC without touching it. It moves the mouse, clicks, scrolls reels, changes the volume, opens apps, switches windows, and runs the user's own custom gestures.
Everything runs locally. No video is stored or sent anywhere.

- **Input:** live webcam frames (RGB).
- **Output:** a gesture label per frame or sequence, turned into an operating-system action.

## 2. Features in version 1

### Activation (avoids accidental triggers)
- **Wake gesture:** hold an open palm for about 1 s to arm Gestura. It goes back to sleep after N idle seconds (configurable).
- **Global hotkey:** toggles Gestura on and off at any time.
- **Status:** a small always-on-top indicator shows the state: sleeping, armed, or the current mode.

### Mouse
| Gesture | Action |
|---|---|
| Index finger pointing, hand moving | Move the cursor (smoothed with the One-Euro filter, relative or absolute mapping) |
| Thumb + index pinch | Left click |
| Thumb + middle pinch | Right click |
| Thumb + index pinch held, then move | Drag & drop |
| Double pinch | Double click |

### Scroll, reels, media and volume
| Gesture | Action |
|---|---|
| Two fingers up, hand moving up/down | Scroll |
| Swipe up / swipe down | Next / previous reel (scroll or ↓/↑, per profile) |
| Open palm (in media mode) | Play / pause |
| Thumb up / thumb down | Volume up / down |
| Fist held | Mute |
| Swipe left / right (media mode) | Previous / next track |

### App launcher and windows
| Gesture | Action |
|---|---|
| Launcher gesture | Shows an on-screen menu of favourite apps; point and pinch to open one |
| Swipe left / right (window mode) | Switch window (Alt+Tab) |
| Swipe down with open palm | Show desktop (Win+D) |
| Custom | Minimize, maximize, screenshot (Win+Shift+S), zoom (Ctrl + / −) |

### Custom gestures and profiles
- **Record your own gesture** in the settings window: about 30 s of examples. A small model retrains on the PC in seconds, and the gesture can be mapped to any action (key combo, app, mouse action).
- **Per-app profiles:** the active profile follows the window in front. For example, the browser uses media gestures, and other apps use the mouse.
- Every mapping, sensitivity and timing can be edited in the settings window.

## 3. How it works

```
webcam ─► MediaPipe Hand Landmarker ─► 21 points × (x,y,z) per hand
          (pre-trained, Google)          │
                                         ├─► normalise (wrist = origin, scale by palm size, mirror left hand)
                                         │
                       ┌─────────────────┴──────────────────┐
                       ▼                                    ▼
        STATIC model (ours, Keras)            DYNAMIC model (ours, Keras)
        one frame: 63 values                  last 30 frames: 30 × 63
        → "pinch", "fist", "open palm"…       → "swipe up", "swipe left"…
                       └──────────────┬─────────────────────┘
                                      ▼
                  gesture state machine (wake/sleep, hold times, cooldowns, profiles)
                                      ▼
                  action layer (Windows SendInput: mouse, keys, scroll; volume; launch app)
```

- **Our models**, trained by us with TensorFlow/Keras and the categorical cross-entropy loss:
  - **Static:** 63 → Dense 128 → Dense 64 → softmax K, on normalised landmarks.
  - **Dynamic:** (30, 63) → Conv1D/GRU → softmax M.
- **Continuous controls** (cursor position, scroll speed, pinch distance) are computed geometrically from the landmarks, not classified.

## 4. Data and training

- **Our own recordings:** a recorder tool saves landmarks only (no images), labelled per gesture, from both of us under several lighting conditions.
- **Public data:** HaGRID (static gestures). ⚠️ Check the licence file in the official repo before use: the original is listed as CC BY-SA 4.0, and v2 as non-commercial research.
- **Training:** extracting landmarks from dataset images and training run on **Kaggle or Colab** in a notebook kept in the repo. The laptop only runs inference.

## 5. Libraries (checked 2026-12-05: latest release, OSV database and pip-audit show no known vulnerabilities)

| Purpose | Library | Version | Released |
|---|---|---|---|
| Hand landmarks | mediapipe | 1.3.0 | 2026-12-03 ✅ tested on this laptop: up to ~31 fps in video mode |
| Camera / images | opencv (pulled in by mediapipe) | 5.1.0.95 | 2026-11-17 |
| Numbers | numpy | 2.5.5 | 2026-11-15 |
| Models | tensorflow / keras | 2.22 / 3.15.1 | already used in TP4 |
| UI (settings window, tray icon, overlay) | PySide6 | 6.12.1 | 2026-12-01 |
| Mouse / keyboard / hotkey | none: Windows `SendInput` and `RegisterHotKey` through `ctypes` (standard library) | – | ✅ checked on this laptop |
| Volume (absolute level) | pycaw (+ comtypes 1.5.0) | 20260927 | 2026-09-26 |
| Brightness (optional) | screen-brightness-control | 0.27.2 | 2026-06-01 |
| Windows .exe | pyinstaller | 6.22.3 | 2026-09-12 |

**Rejected:**
- pyautogui: last release 2023-05-24.
- pystray: last release 2023-09-17. PySide6 provides a tray icon anyway.
- pynput: maintained, but not needed. The two Windows calls we use are direct, so one dependency less.

## 6. Milestones

1. ✅ **Core loop:** camera → landmarks → live skeleton preview, with FPS measured on the real webcam.
2. ✅ **Mouse mode:** cursor, clicks, drag. Wake gesture and hotkey.
3. ⏳ **Data recorder** ✅ (`tools/record_gestures.py`, format in DATASET.md), **dataset builder** ✅ (`tools/build_dataset.py`), **training notebook** ✅ (`notebooks/train_gestures.ipynb`), **NumPy model runner** ✅ (`gestura/infrastructure/gesture_model.py`), **live recognition** ✅ (`gestura/application/gesture_recognition.py`) and **evaluation on unseen recordings** ✅ (`tools/evaluate_models.py`). The first models didn't hold up on unseen data (DIFFICULTIES.md); next: more varied recordings, retraining, then their use in the app once they beat the rules.
4. **Scroll, reels, media, volume.**
5. **App launcher and window actions.**
6. **Settings UI:** mappings, per-app profiles, record your own gesture.
7. **Evaluation:** target 95% on recordings never trained on (each pose, swipes found, swipes detected that were real; see DATASET.md), accuracy and confusion matrix per gesture, latency, false triggers per minute. Then the `.exe`, README and slides.

## 7. Known risks (to measure, not assumed)

- Accidental triggers. Mitigated by the wake gesture, hold times and cooldowns, and measured as false triggers per minute.
- Cursor jitter from landmark noise. Mitigated by the One-Euro filter.
- Poor lighting and backlight. Will be tested and reported in the results.
- Some apps run as administrator. Windows blocks input sent from a normal app to elevated windows (UIPI), so this needs testing.
- Brightness control works only on displays that support it. It needs testing on our screens.
