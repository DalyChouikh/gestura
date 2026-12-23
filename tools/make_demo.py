"""Draws the demo film (tools/demo/Film.qml) frame by frame, for the README and for posts.

    python tools/make_demo.py film.mp4 --size 1920x1080
    python tools/make_demo.py film-tall.mp4 --size 1080x1350
    python tools/make_demo.py demo.gif --size 960x540 --fps 15 --from 5.6 --to 23.0

It is an animation, drawn with the app's own hands and glass, not a recording. ``--shots`` is a folder with pictures of
the app (live1, live3 and live4.jpg). Needs ffmpeg, and a display (Linux: xvfb-run).
"""

from __future__ import annotations

import argparse
import multiprocessing as mp
import os
import subprocess
import sys
import tempfile
from pathlib import Path

LENGTH = 32.0
#: What the hand does: from when, which pose. It bends from one into the next in 0.32 s.
HAND = [
    (0.0, "fist"), (3.3, "open_palm"), (5.5, "point"), (7.33, "pinch_index"), (9.12, "point"), (10.4, "pinch_index"),
    (10.9, "point"), (11.7, "two_fingers"), (15.8, "point"), (20.1, "thumbs_up"),
]  # fmt: skip
BEND = 0.32


def draw(args: tuple[int, list[float], tuple[int, int], str, str]) -> None:
    worker, times, (width, height), shots, folder = args
    from PySide6.QtCore import QUrl
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQml import QQmlApplicationEngine

    from gestura.ui.app import prepare
    from gestura.ui.items import PaintedHand, hand_shapes

    prepare()
    app = QGuiApplication([])
    engine = QQmlApplicationEngine()
    engine.warnings.connect(lambda found: print(*(w.toString() for w in found), sep="\n", file=sys.stderr))
    shapes = hand_shapes()
    engine.setInitialProperties(
        {
            "width": width, "height": height, "shots": QUrl.fromLocalFile(shots).toString(),
            "points": [[float(x), float(y)] for x, y, _ in shapes["open_palm"]],
        }
    )  # fmt: skip
    engine.load(QUrl.fromLocalFile(str(Path(__file__).parent / "demo" / "Film.qml")))
    window = engine.rootObjects()[0]
    hand = window.findChild(PaintedHand, "glyph")
    for n, t in enumerate(times):
        window.setProperty("t", t)
        k = max(i for i, (start, _) in enumerate(HAND) if start <= t)
        x = min(1.0, (t - HAND[k][0]) / BEND) if k else 1.0
        hand.bend(shapes[HAND[max(k - 1, 0)][1]], shapes[HAND[k][1]], x * x * (3 - 2 * x))
        app.processEvents()
        if n == 0:
            window.grabWindow()  # the first frame has no pictures behind the glass yet
        window.grabWindow().save(f"{folder}/{round(t * 1000):06d}.png")
    del window, hand, engine
    print(f"part {worker} done", flush=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("output", type=Path)
    parser.add_argument("--size", default="1920x1080")
    parser.add_argument("--fps", type=float, default=30)
    parser.add_argument("--from", dest="start", type=float, default=0.0)
    parser.add_argument("--to", dest="stop", type=float, default=LENGTH)
    parser.add_argument("--shots", type=Path, default=Path("docs/images"))
    parser.add_argument("--jobs", type=int, default=os.cpu_count() or 1)
    parser.add_argument("--frames", type=Path, help="keep the frames here")
    args = parser.parse_args()
    width, height = (int(v) for v in args.size.split("x"))
    count = round((args.stop - args.start) * args.fps)
    times = [args.start + i / args.fps for i in range(count)]
    folder = args.frames or Path(tempfile.mkdtemp())
    folder.mkdir(parents=True, exist_ok=True)
    size = -(-count // args.jobs)
    parts = [times[i : i + size] for i in range(0, count, size)]
    shots = str(args.shots.resolve())
    with mp.get_context("spawn").Pool(len(parts)) as pool:
        pool.map(draw, [(i, part, (width, height), shots, str(folder)) for i, part in enumerate(parts)])
    if args.output.suffix in (".mp4", ".gif"):
        encode(folder, args.output, args.fps)
        print(f"{args.output}: {args.output.stat().st_size / 1e6:.1f} MB")
    return 0


def encode(folder: Path, output: Path, fps: float) -> None:
    source = ["-framerate", str(fps), "-pattern_type", "glob", "-i", f"{folder}/*.png"]
    if output.suffix == ".gif":
        use = "paletteuse=dither=bayer:bayer_scale=4:diff_mode=rectangle"
        how = ["-filter_complex", f"split[a][b];[a]palettegen=stats_mode=diff[p];[b][p]{use}"]
    else:
        how = ["-c:v", "libx264", "-crf", "16", "-preset", "slow", "-pix_fmt", "yuv420p", "-movflags", "+faststart"]
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", *source, *how, str(output)], check=True)  # noqa: S603, S607


if __name__ == "__main__":
    raise SystemExit(main())
