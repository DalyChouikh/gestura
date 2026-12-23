"""Puts the trailer together: the scenes, the app's own part, the sound.

    node tools/trailer/render.mjs FRAMES --size 1920x1080          # the scenes: about an hour; it can resume
    python tools/trailer/sound.py trailer.wav                      # the music and the noises
    python tools/make_trailer.py trailer.mp4 --frames FRAMES --sound trailer.wav --size 1920x1080

It draws the frames that render.mjs leaves out, the ones with the real app in them, into the same folder, and joins
everything. Use 1080x1350 for the tall one. Needs ffmpeg, and a display (Linux: xvfb-run).
"""

from __future__ import annotations

import argparse
import json
import multiprocessing as mp
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).parent / "trailer"
LINE = json.loads((HERE / "timeline.json").read_text())
FPS = LINE["fps"]


def draw(args: tuple[list[int], tuple[int, int], str, str]) -> None:
    frames, (width, height), shots, folder = args
    from PySide6.QtCore import QUrl
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQml import QQmlApplicationEngine

    from gestura.ui.app import prepare

    prepare()
    app = QGuiApplication([])
    engine = QQmlApplicationEngine()
    engine.warnings.connect(lambda found: print(*(w.toString() for w in found), sep="\n", file=sys.stderr))
    engine.setInitialProperties(
        {
            "width": width,
            "height": height,
            "shots": QUrl.fromLocalFile(shots).toString(),
            "line": LINE,
            "t": frames[0] / FPS,
        }
    )
    engine.load(QUrl.fromLocalFile(str(HERE / "App.qml")))
    window = engine.rootObjects()[0]
    for n, frame in enumerate(frames):
        window.setProperty("t", frame / FPS)
        app.processEvents()
        for _ in range(5 if n == 0 else 0):  # at first it has neither its size nor its pictures
            window.grabWindow()
            app.processEvents()
        window.grabWindow().save(f"{folder}/{frame:05d}.png")
    del window, engine


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("output", type=Path)
    parser.add_argument("--frames", type=Path, required=True, help="where render.mjs put the scenes")
    parser.add_argument("--sound", type=Path)
    parser.add_argument("--size", default="1920x1080")
    parser.add_argument("--shots", type=Path, default=Path("docs/images"))
    parser.add_argument("--jobs", type=int, default=2)
    parser.add_argument("--only-app", action="store_true", help="draw the app's part and stop")
    args = parser.parse_args()
    width, height = (int(v) for v in args.size.split("x"))
    at, end = LINE["at"], round(LINE["end"] * FPS)
    back = at["pause"] - 2 * 60 / LINE["bpm"]["king"]  # the film leaves the app two beats before the pause
    ours = [n for n in range(end) if at["app"] <= n / FPS < back or n / FPS >= at["card"]]
    args.frames.mkdir(parents=True, exist_ok=True)
    left = [n for n in ours if not (args.frames / f"{n:05d}.png").exists()]
    if left:
        size = -(-len(left) // args.jobs)
        parts = [left[i : i + size] for i in range(0, len(left), size)]
        with mp.get_context("spawn").Pool(len(parts)) as pool:
            pool.map(draw, [(part, (width, height), str(args.shots.resolve()), str(args.frames)) for part in parts])
    if args.only_app:
        return 0
    missing = [n for n in range(end) if not (args.frames / f"{n:05d}.png").exists()]
    if missing:
        print(
            f"{len(missing)} frames are missing, the first is {missing[0]} ({missing[0] / FPS:.2f} s)", file=sys.stderr
        )
        return 1
    encode(args.frames, args.sound, args.output)
    print(f"{args.output}: {args.output.stat().st_size / 1e6:.1f} MB")
    return 0


def encode(frames: Path, sound: Path | None, output: Path) -> None:
    command = ["ffmpeg", "-loglevel", "error", "-y", "-framerate", str(FPS), "-i", f"{frames}/%05d.png"]
    if sound:
        command += ["-i", str(sound), "-c:a", "aac", "-b:a", "256k"]
    command += ["-c:v", "libx264", "-crf", "18", "-preset", "medium", "-profile:v", "high", "-pix_fmt", "yuv420p"]
    command += ["-vf", "scale=out_color_matrix=bt709:out_range=tv"]
    command += ["-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709"]
    command += ["-t", str(LINE["end"]), "-movflags", "+faststart", str(output)]
    subprocess.run(command, check=True)  # noqa: S603


if __name__ == "__main__":
    raise SystemExit(main())
