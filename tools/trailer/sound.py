"""The trailer's sound: the three tracks as the film plays them, and every noise the characters and the app make.

    python tools/trailer/sound.py trailer.wav [--tracks FOLDER] [--stems FOLDER]

It reads the same timeline.json as the pictures, so a flick is heard on the frame where the hand arrives. ``--tracks``
keeps the finished tracks, which take a while. Nothing here is a recording: the noises are computed.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import music as m
import numpy as np
import pedalboard as pb
import pyloudnorm
import soundfile
from music import SR, fx, level, put, seconds, stereo, sweep
from scipy import signal

LINE = json.loads((Path(__file__).parent / "timeline.json").read_text())
AT = LINE["at"]
N = seconds(LINE["end"])
rng = np.random.default_rng(11)


def noise(length: float) -> np.ndarray:
    return rng.normal(size=seconds(length))


def band(x: np.ndarray, low: float, high: float, order: int = 2) -> np.ndarray:
    return signal.sosfilt(signal.butter(order, [low, high], "bp", fs=SR, output="sos"), x)


def ramp(t: np.ndarray, a: float, b: float) -> np.ndarray:
    x = np.clip((t - a) / (b - a), 0, 1)
    return x * x * (3 - 2 * x)


def peak(x: np.ndarray, db: float) -> np.ndarray:
    return x * 10 ** (db / 20) / np.abs(x).max()


def panned(x: np.ndarray, pan: np.ndarray) -> np.ndarray:
    angle = (np.clip(pan, -1, 1) + 1) * np.pi / 4
    return np.stack([x * np.cos(angle), x * np.sin(angle)]) * np.sqrt(2)


def wander(n: int, slow: float) -> np.ndarray:
    """A smooth random line between 0 and 1."""
    count = int(n / SR / slow) + 4
    points = rng.uniform(0, 1, count)
    x = np.arange(n) / SR / slow
    i = x.astype(int)
    f = x - i
    f = f * f * (3 - 2 * f)
    return points[i] * (1 - f) + points[i + 1] * f


# --- the noises ------------------------------------------------------------------------------------------------------


def wind(length: float) -> np.ndarray:
    """Outside, behind the window: a low roar and a whistle that wanders."""
    n = seconds(length)
    out = np.zeros((2, n))
    for side in range(2):
        gust = 0.35 + 0.65 * wander(n, 1.1)
        roar = signal.sosfilt(signal.butter(2, 420, "lp", fs=SR, output="sos"), noise(length)[:n]) * gust
        tone = sweep(noise(length)[:n], 380 + 520 * wander(n, 0.8), 9.0)[0]
        tone = signal.sosfilt(signal.butter(1, 300, "hp", fs=SR, output="sos"), tone) * gust**2
        out[side] = roar / roar.std() + 0.55 * tone / tone.std()
    return out


def cloth(length: float, rough: float = 1.0) -> np.ndarray:
    n = seconds(length)
    t = np.arange(n) / n
    grain = np.interp(np.arange(n), np.arange(0, n, 260), rng.uniform(0, 1, len(np.arange(0, n, 260))) ** 2.2)
    shape = np.sin(np.pi * t**0.7) ** 1.3
    x = band(noise(length)[:n], 500, 5200) * (0.25 + rough * grain) * shape
    return panned(x + 0.6 * band(noise(length)[:n], 110, 420) * shape, 0.25 * (wander(n, 0.2) - 0.5) - 0.15)


def whoosh(way: str, long: float = 0.62, arrive: float = 0.36, heavy: float = 0.0) -> np.ndarray:
    """Air around a quick hand. It is loudest just before `arrive`, travels with the hand and rises or falls with it."""
    n = seconds(long)
    t = np.arange(n) / SR
    swell = np.exp(-(np.where(t < arrive - 0.03, (t - arrive + 0.03) / 0.105, (t - arrive + 0.03) / 0.13) ** 2))
    if way == "up":
        tone = 500 * 2 ** (3.0 * ramp(t, arrive - 0.22, arrive + 0.1))
    elif way == "down":
        tone = 3600 * 2 ** (-3.0 * ramp(t, arrive - 0.22, arrive + 0.12))
    else:
        tone = 520 + 2900 * swell
    x = sweep(noise(long)[:n], tone, 1.7)[0] - 0.75 * sweep(noise(long)[:n], tone * 0.35, 0.8)[0]
    x = x * swell + heavy * sweep(noise(long)[:n], 90 + 260 * swell, 1.2)[0] * swell * 2.2
    where = {"right": 1.0, "left": -1.0}.get(way, 0.0) * (ramp(t, arrive - 0.17, arrive + 0.06) * 1.7 - 0.85)
    return panned(x, where)


def pop() -> np.ndarray:
    """A hand out of a quilt: a cork."""
    n = seconds(0.2)
    t = np.arange(n) / SR
    f = 260 + 900 * (1 - np.exp(-t / 0.018))
    body = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t / 0.032) * np.minimum(1, t / 0.0015)
    return body + 0.35 * band(noise(0.2), 700, 5000) * np.exp(-t / 0.006)


def click(up: bool = False) -> np.ndarray:
    n = seconds(0.05)
    t = np.arange(n) / SR
    base = 2350 if up else 1750
    ring = sum(
        np.sin(2 * np.pi * f * t + p) * a
        for f, p, a in ((base, 0, 1), (base * 1.63, 1, 0.6), (base * 2.7, 2, 0.35), (310, 0, 0.8))
    )
    return ring * np.exp(-t / 0.0042) + 0.6 * band(noise(0.05), 2500, 9000) * np.exp(-t / 0.0016)


def thump(low: float = 72, soft: float = 0.09) -> np.ndarray:
    n = seconds(0.5)
    t = np.arange(n) / SR
    body = np.sin(2 * np.pi * (low * t + 2.2 * (1 - np.exp(-t / 0.02)))) * np.exp(-t / soft) * np.minimum(1, t / 0.002)
    return body + 0.5 * band(noise(0.5), 120, 900) * np.exp(-t / 0.028)


def puff(long: float = 0.5) -> np.ndarray:
    n = seconds(long)
    t = np.arange(n) / SR
    shape = np.minimum(1, t / 0.012) * np.exp(-t / 0.11)
    return np.stack([sweep(noise(long)[:n], 900 + 3200 * np.exp(-t / 0.07), 0.6)[0] * shape for _ in range(2)])


def boom(long: float = 2.2) -> np.ndarray:
    n = seconds(long)
    t = np.arange(n) / SR
    f = 38 + 75 * np.exp(-t / 0.07)
    low = np.tanh(2.0 * np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t / 0.5)) * np.minimum(1, (long - t) / 0.3)
    wash = np.stack(
        [sweep(noise(long)[:n], 300 + 7000 * np.exp(-t / 0.22), 0.6)[0] * np.exp(-t / 0.4) for _ in range(2)]
    )
    return stereo(low) * 0.9 + 0.35 * wash


def riser(long: float) -> np.ndarray:
    n = seconds(long)
    k = np.arange(n) / n
    air = np.stack([sweep(noise(long)[:n], 300 * 2 ** (4.9 * k), 2.2)[0] for _ in range(2)])
    tone = sum(m.saw(1, n) * 0 + np.sin(2 * np.pi * np.cumsum(110 * r * 2 ** (2 * k)) / SR) for r in (1, 1.005, 1.5))
    shake = 0.6 + 0.4 * np.sign(np.sin(2 * np.pi * np.cumsum(2.13 * 2 ** (np.floor(k * 4) * 0.75)) / SR))
    return (air + 0.10 * stereo(tone) * shake) * k**2.2


def applause(long: float, people: int = 90) -> np.ndarray:
    out = np.zeros((2, seconds(long + 0.2)))
    for _ in range(people):
        pan, far, tone = rng.uniform(-1, 1), rng.uniform(0.25, 1) ** 1.5, rng.uniform(700, 1700)
        n = seconds(0.06)
        hit = band(rng.normal(size=n), tone, tone * 2.4) * np.exp(-np.arange(n) / SR / rng.uniform(0.005, 0.011))
        step = rng.uniform(0.17, 0.27)
        when = rng.uniform(0, 0.35)
        while when < long:
            put(out, stereo(hit, pan), when, far * rng.uniform(0.6, 1))
            when += step * rng.uniform(0.86, 1.14)
    return fx(out, pb.Reverb(0.75, 0.4, 0.35, 0.8, 1.0))[:, : seconds(long)]


def cheer(long: float, voices: int = 26) -> np.ndarray:
    """A hall that says "ooh": many voices, each with its own height, through the vowel's formants."""
    n = seconds(long)
    t = np.arange(n) / SR
    out = np.zeros((2, n))
    for _ in range(voices):
        start, high = rng.uniform(0, 0.28), rng.uniform(150, 420)
        f = high * (
            1
            + 0.28 * np.sin(np.pi * np.clip((t - start) / (long * 0.8), 0, 1))
            + 0.012 * np.sin(2 * np.pi * rng.uniform(4.5, 6.5) * t)
        )
        source = signal.sawtooth(2 * np.pi * np.cumsum(f) / SR) + 0.35 * rng.normal(size=n)
        vowel = sum(band(source, lo, hi, 1) * a for lo, hi, a in ((330, 560, 1), (780, 1150, 0.7), (2400, 3200, 0.22)))
        out += stereo(
            vowel * ramp(t, start, start + 0.2) * (1 - ramp(t, long * 0.45, long)), rng.uniform(-0.9, 0.9)
        ) * rng.uniform(0.4, 1)
    return fx(out, pb.HighpassFilter(220), pb.Reverb(0.85, 0.35, 0.5, 0.7, 1.0))


def whale(long: float = 1.7) -> np.ndarray:
    n = seconds(long)
    t = np.arange(n) / SR
    k = t / long
    f = (
        220
        * 2 ** (np.interp(k, [0, 0.25, 0.55, 0.8, 1], [0, 7, 3, 12, 8]) / 12)
        * (1 + 0.012 * np.sin(2 * np.pi * 5 * t))
    )
    phase = 2 * np.pi * np.cumsum(f) / SR
    x = sum(np.sin(phase * h) * a for h, a in ((1, 1), (2, 0.45), (3, 0.2), (0.5, 0.5))) * np.sin(np.pi * k) ** 0.7
    return fx(stereo(x), pb.Delay(0.31, 0.45, 0.35), pb.Reverb(0.95, 0.2, 0.7, 0.6, 1.0))


def bells(notes: list[tuple[float, float, float, int]], length: float, program: int = 11) -> np.ndarray:
    return fx(m.play(program, notes, length), pb.HighpassFilter(180), pb.Reverb(0.7, 0.4, 0.3, 0.8, 1.0))


# --- the music, as the film plays it ---------------------------------------------------------------------------------


def tracks(folder: Path | None) -> dict[str, np.ndarray]:
    found = {}
    for name, make in (("elise", m.elise), ("turca", m.turca), ("king", m.king)):
        file = folder / f"{name}.wav" if folder else None
        if file and file.exists():
            found[name] = soundfile.read(file)[0].T
            continue
        found[name] = make()
        if file:
            file.parent.mkdir(parents=True, exist_ok=True)
            soundfile.write(file, found[name].T, SR, subtype="FLOAT")
    return found


def slowing(x: np.ndarray) -> np.ndarray:
    """The last moments of a track that gets pushed away: it runs down like a record under a finger."""
    n = x.shape[-1]
    k = np.arange(n) / n
    where = np.cumsum((1 - k) ** 1.4)
    return np.stack([np.interp(where, np.arange(n), c) for c in x]) * (1 - k**3)


def soundtrack(found: dict[str, np.ndarray]) -> np.ndarray:
    out = np.zeros((2, N))
    pieces = LINE["music"]
    for i, piece in enumerate(pieces):
        long = seconds(piece["to"] - piece["from"])
        x = found[piece["track"]][:, :long].copy()
        x = (
            x
            * 10 ** ({"elise": -11.0, "turca": -10.6, "king": -10.0}[piece["track"]] / 20)
            / 10 ** (pyloudnorm.Meter(SR).integrated_loudness(found[piece["track"]].T) / 20)
        )
        if i + 1 < len(pieces):  # someone flicks it away
            give = seconds(0.16)
            x[:, -give:] = slowing(x[:, -give:])
        else:  # someone pauses it: nothing is left but the room
            x[:, -240:] *= np.linspace(1, 0, 240)
        x[:, :48] *= np.linspace(0, 1, 48)
        put(out, x, piece["from"])
    t = np.arange(N) / SR

    # first from the laptop's own small speakers, then the film joins in
    small = fx(
        np.tile(out[:, : seconds(AT["over"])].mean(0), (2, 1)),
        pb.HighpassFilter(420),
        pb.HighpassFilter(300),
        pb.PeakFilter(1400, 5, 0.8),
        pb.LowpassFilter(4600),
        pb.Reverb(0.25, 0.7, 0.2, 0.9),
    )
    into = ramp(t, AT["groove"] - 0.03, AT["groove"] + 0.03)
    small = np.pad(small, ((0, 0), (0, N - small.shape[1]))) * 0.75
    out = out * into + small * (1 - into)

    # the thumbs turn it up: one step on each beat, as the bar in the picture does
    beat = 60 / LINE["bpm"]["king"]
    step = np.floor((t - AT["volume"]) / beat)
    db = np.where((t >= AT["volume"]) & (t < AT["drop"]), np.clip(-10.5 + 1.5 * step, -10.5, 0), 0.0)
    gain = signal.sosfiltfilt(signal.butter(1, 30, fs=SR, output="sos"), 10 ** (db / 20))
    # and it steps back for a moment while a hand flies past
    for name in ("right1", "right2", "left", "up1", "up2", "down", "right3", "slide1", "slide2", "slide3"):
        gain *= 1 - 0.42 * np.exp(-(((t - AT[name] + 0.04) / 0.1) ** 2))
    gain *= 1 - 0.4 * ramp(t, 30.75, 30.95) * (1 - ramp(t, 31.8, 32.2))  # for the whale
    gain *= 1 - 0.32 * ramp(t, AT["app"], AT["app"] + 0.3) * (1 - ramp(t, 44.3, 44.6875))  # and under the app
    return out * gain


# --- everything else -------------------------------------------------------------------------------------------------


def effects() -> np.ndarray:
    out = np.zeros((2, N))
    t = np.arange(N) / SR

    # the evening, which is cold; it comes back when the music stops
    air = level(wind(LINE["end"]), -25)[:, :N]
    air *= (
        ramp(t, 0.0, 0.7)
        * (1 - 0.6 * ramp(t, AT["pop"], AT["point"]))
        * (1 - 0.92 * ramp(t, AT["play"] - 0.1, AT["groove"]))
        * (1 - ramp(t, AT["over"], AT["over"] + 0.5) * (t < AT["pause"]))
    )
    air *= np.where(
        t >= AT["pause"],
        1.35 * ramp(t, AT["pause"], AT["pause"] + 0.25) * (1 - 0.85 * ramp(t, AT["card"] - 0.2, AT["card"] + 0.8)),
        1,
    )
    out += air

    def add(x: np.ndarray, at: float, db: float, room: float = 0.0) -> None:
        x = x if x.ndim == 2 else stereo(x)
        if room:
            x = fx(np.pad(x, ((0, 0), (0, seconds(0.5)))), pb.Reverb(0.3, 0.6, room, 1 - room / 2, 0.8))
        put(out, peak(x, db), at)

    # under the quilt
    add(cloth(0.5), AT["eyes"] - 0.1, -21)
    add(cloth(0.95, 1.6), AT["shiver"], -14, 0.1)
    for i in range(12):  # teeth
        n = seconds(0.02)
        tick = band(rng.normal(size=n), 1500, 3800) * np.exp(-np.arange(n) / SR / 0.0022)
        add(tick, AT["shiver"] + 0.1 + i * 0.0683, -17 - (3 if i % 2 else 0) - 0.4 * i, 0.12)
    add(cloth(0.7), AT["wide"] - 0.1, -23)

    # the hand arrives, and the laptop sees it
    add(cloth(0.42, 1.4), AT["pop"] - 0.16, -11, 0.1)
    add(whoosh("up", 0.55, 0.3), AT["pop"] - 0.2, -17)
    add(pop(), AT["pop"] + 0.02, -5, 0.12)
    add(bells([(0, 0.5, 76, 84), (0.11, 0.9, 81, 92)], 2.0), AT["wake"], -11)
    add(bells([(0, 0.4, 88, 70)], 1.4), AT["point"] + 0.14, -16)
    add(click(), AT["play"] - 0.012, -5, 0.12)
    add(click(True), AT["play"] + 0.2, -11, 0.12)

    # flicks
    for name, way in (
        ("right1", "right"),
        ("right2", "right"),
        ("left", "left"),
        ("up1", "up"),
        ("up2", "up"),
        ("down", "down"),
        ("slide1", "up"),
        ("slide2", "up"),
        ("slide3", "up"),
    ):
        add(whoosh(way, heavy=0.4), AT[name] - 0.38, -3.5)
        add(thump(105, 0.035), AT[name] + 0.3, -18)  # the page settles

    # the kitchen
    for when, db in ((AT["baker"] + 0.005, -11), (AT["baker"] + 1.0, -9.5), (AT["down"] + 1.0, -13)):
        add(thump(), when, db, 0.1)
        add(puff(0.35), when + 0.01, db - 9)
    for name in ("up1", "up2", "down"):
        add(puff(), AT[name] + 0.01, -13)

    # the hall
    add(whoosh("right", 0.9, 0.55, 1.3), AT["stage"] - 0.57, -3)
    add(boom(), AT["stage"], -10)
    clapping = applause(3.4)
    k = np.arange(clapping.shape[1]) / SR
    add(clapping * (1 - ramp(k, 0.9, 3.1)), AT["stage"] + 0.02, -13)
    for when in (AT["slide1"] + 0.42, AT["slide1"] + 0.66):  # one of the whale's two heartbeats
        add(thump(48, 0.13), when, -5 if when < AT["slide1"] + 0.5 else -8)
    add(whale(), AT["slide2"] + 0.3, -7.5)
    clapping = applause(1.9)
    k = np.arange(clapping.shape[1]) / SR
    add(clapping * ramp(k, 0, 0.3) * (1 - ramp(k, 0.8, 1.8)), AT["slide3"] + 0.35, -18)

    # louder
    beat = 60 / LINE["bpm"]["king"]
    for i, note in enumerate((69, 71, 72, 74, 76, 77, 80, 81)):
        add(bells([(0, 0.12, note + 12, 100)], 0.7, 13), AT["volume"] + i * beat, -12 + 0.6 * i)
    for i in range(3):  # each picture slides in
        add(whoosh("left" if i else "up", 0.5, 0.25), AT["volume"] + i * 2 * beat - 0.08, -14)
    add(puff(), AT["volume"] + 2 * beat, -22)
    add(riser(4 * beat), AT["drop"] - 4 * beat, -11)

    # the drop
    add(boom(2.6), AT["drop"], -5)
    for i in range(5):  # party poppers
        add(
            stereo(
                pop() + 0.8 * band(noise(0.2), 900, 7000) * np.exp(-np.arange(seconds(0.2)) / SR / 0.02), (i - 2) * 0.4
            ),
            AT["drop"] + 0.02 + 0.023 * ((i * 3) % 5),
            -13,
        )
    clapping = applause(3.6, 120)
    k = np.arange(clapping.shape[1]) / SR
    add(clapping * (1 - 0.75 * ramp(k, 0.9, 1.1)) * (1 - ramp(k, 2.9, 3.6)), AT["drop"], -14)
    add(cheer(2.2), AT["drop"] + 0.02, -15)
    add(cheer(1.3), AT["drop"] + 6 * beat - 0.05, -18)
    spin = whoosh("up", 0.9, 0.35)
    k = np.arange(spin.shape[1]) / SR
    add(spin * (0.55 + 0.45 * np.sin(2 * np.pi * 7 * k)), AT["drop"] + 2 * beat - 0.1, -15)  # the dough goes up
    add(puff(), AT["drop"] + 2 * beat, -17)

    # the app, the pause, the quilt again
    add(whoosh("up", 0.8, 0.4), AT["app"] - 0.36, -8)
    add(bells([(0, 1.2, 81, 70), (0.06, 1.2, 88, 62), (0.12, 1.2, 93, 54)], 2.6), AT["app"] + 0.06, -12)
    add(click(), AT["pause"] - 0.012, -3.5, 0.2)
    add(click(True), AT["pause"] + 0.16, -11, 0.2)
    add(cloth(0.75, 1.5), AT["hide"] - 0.05, -10, 0.1)
    add(pop()[::-1] * 0.5, AT["hide"] + 0.33, -17)

    # the end: the first song again, very small
    half = 60 / LINE["bpm"]["elise"] / 2
    tune = [(0, 76), (1, 75), (2, 76), (3, 75), (4, 76), (5, 71), (6, 74), (7, 72), (8, 69)]
    notes = [(0.1 + u * half, 0.9 if n != 69 else 2.4, n + 12, 88 if u % 4 == 0 else 74) for u, n in tune]
    box = (
        m.play(10, notes, 5.0)
        + 0.7 * m.play(8, notes, 5.0)
        + 0.45 * m.play(0, [(a, d, n - 12, v - 16) for a, d, n, v in notes], 5.0)
    )
    under = m.play(
        89, [(0.05, 4.6, n, 62) for n in (45, 57, 64)] + [(0.1 + 8 * half, 1.6, n, 60) for n in (60, 72)], 5.0
    )
    end = level(fx(box, pb.HighpassFilter(150), pb.Reverb(0.8, 0.4, 0.4, 0.75, 1.0)), -15) + level(
        fx(under, pb.LowpassFilter(1800)), -23
    )
    k = np.arange(end.shape[1]) / SR
    put(out, end * (1 - ramp(k, 4.2, 4.98)), AT["card"])
    add(thump(58, 0.16), AT["card"] + 0.06, -10)
    return out


def master(x: np.ndarray, loud: float = -14.0, top: float = -1.0) -> np.ndarray:
    """At the loudness that players expect, with no peak above `top` dB, also not between the samples."""
    for _ in range(4):
        x = x * 10 ** ((loud - pyloudnorm.Meter(SR).integrated_loudness(x.T)) / 20)
        high = signal.resample_poly(x, 4, 1, axis=1)
        over = np.maximum(1.0, np.abs(high).max(0) / 10 ** ((top - 0.1) / 20)).reshape(-1, 4).max(1)
        window = seconds(0.004)
        hold = np.lib.stride_tricks.sliding_window_view(np.pad(over, (window, window)), 2 * window + 1).max(1)
        shape = signal.windows.hann(2 * window + 1)
        x = x / signal.fftconvolve(np.pad(hold, window, mode="edge"), shape / shape.sum(), mode="valid")
    return x


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("output", type=Path)
    parser.add_argument("--tracks", type=Path)
    parser.add_argument("--stems", type=Path, help="write music and noises apart, too")
    args = parser.parse_args()
    songs, noises = soundtrack(tracks(args.tracks)), effects()
    if args.stems:
        args.stems.mkdir(parents=True, exist_ok=True)
        soundfile.write(args.stems / "music.wav", songs.T, SR, subtype="FLOAT")
        soundfile.write(args.stems / "effects.wav", noises.T, SR, subtype="FLOAT")
    soundfile.write(args.output, master(songs + noises).T, SR, subtype="PCM_24")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
