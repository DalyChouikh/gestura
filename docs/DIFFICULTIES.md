# Difficulties log

Problems that really happened while building Gestura, written down when they happened. This feeds Part 6 of the presentation.

---

## 2026-12-05 · Benchmark output garbled in the Windows console

**Problem.** The first real-webcam benchmark printed the camera description with broken characters.

**Observed** (`python -m gestura --benchmark 10 --backend msmf`):

```
"source": "Camera 0 � 640�480 � 30 fps � MSMF",
```

**Cause.**
- The description contains the Unicode characters `·` and `×`.
- On Windows, Python's `sys.stdout` uses the console's legacy code page, not UTF-8. These characters therefore reached the terminal as bytes it could not decode.

**Fix.** Before printing the JSON report, `__main__._benchmark` reconfigures stdout to UTF-8 (`sys.stdout.reconfigure(encoding="utf-8")`).

---

## 2026-12-05 · MediaPipe's native INFO logs are not silenced (open)

**Problem.** Every start prints MediaPipe/LiteRT messages to stderr, even at log level WARNING. Examples: `INFO: Created TensorFlow Lite XNNPACK delegate for CPU.` and `E0000 ... Failed to register engine: ALREADY_EXISTS`.

**Tried.** Setting `GLOG_minloglevel=2` before importing MediaPipe removed nothing visible in the output above.

**Status.** Cosmetic: tracking works normally. The installed GUI launcher runs without a console, so users never see these messages. To investigate later.

---

## 2026-12-05 · Left and right hands were swapped

**Problem.** In the preview, the user's right hand was labelled "Left" and the left hand "Right". This was reported by the user while testing milestone 1 with the mirrored (selfie) view, which is the default.

**Cause.** The tracker assumed that MediaPipe's handedness label already describes the user's real hand when the image is mirrored, so it only swapped labels for non-mirrored frames. This assumption was wrong: the real test showed the label is the *opposite* of the real hand on mirrored frames.

**Fix.** The swap was inverted: the label is now swapped exactly when the frame is mirrored (`resolve_handedness` in `mediapipe_tracker.py`). The unit test `test_handedness_follows_the_real_hand` pins this behaviour.

**Lesson.** Check the model's conventions against a real measurement before relying on them.

---

## 2026-12-05 · Gesture rules tuned on synthetic hands failed on a real hand

**Problem.** The first version of the open-palm rule passed the unit tests on synthetic hands. On a real open hand (MediaPipe sample photo `woman_hands.jpg`), it answered `none` instead of `open_palm`.

**Observed** (features printed by a check script):

```
woman_hands.jpg Left extended(T,I,M,R,P)= (True, True, True, True, True) pinch_index=0.56 ... -> none
```

**Cause.** The rule also required the thumb tip to be more than 0.6 palm lengths from the index tip, to exclude half-closed pinches. In a relaxed real hand the thumb rests closer to the index (0.56). In parallel, the first synthetic test hand showed that one "finger extended" ratio (1.15) is too strict for the thumb, whose last segment is short.

**Fix.**
- The open-palm limit is now 0.45, the same as the pinch release threshold.
- The thumb has its own extension ratio, 1.05.
- After the fix, the same photo gives `open_palm`, and a thumbs-up photo correctly gives four curled fingers with the thumb extended.

**Next.** The thresholds will be checked on our own recorded data in milestone 3. The live status panel shows the pinch values to help tune them.
