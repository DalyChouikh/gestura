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
