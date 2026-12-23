"""The three tracks of the trailer: tunes everybody knows and nobody owns, arranged for it, all in A minor.

Beethoven's "Für Elise" as lo-fi, Mozart's "Rondo alla Turca" as disco, Grieg's "In the Hall of the Mountain King" for a
big room. The composers died in 1827, 1791 and 1907, so the tunes are in the public domain; the arrangements are ours.

Everything is played here: the drums and synthesisers are computed, the rest comes from the Fluid R3 sound font (MIT).
"""

from __future__ import annotations

from functools import cache
from itertools import pairwise

import fluidsynth
import numpy as np
import pedalboard as pb
import pyloudnorm
from numba import njit
from scipy import signal

SR = 48000
SOUND_FONT = "/usr/share/sounds/sf2/FluidR3_GM.sf2"
rng = np.random.default_rng(7)


def seconds(n: float) -> int:
    return round(n * SR)


def hz(note: float) -> float:
    return 440.0 * 2 ** ((note - 69) / 12)


def fx(x: np.ndarray, *effects: pb.Plugin) -> np.ndarray:
    return pb.Pedalboard(list(effects))(x.astype(np.float32), SR)


def stereo(x: np.ndarray, pan: float = 0.0) -> np.ndarray:
    angle = (pan + 1) * np.pi / 4
    return np.stack([x * np.cos(angle), x * np.sin(angle)]) * np.sqrt(2)


def level(x: np.ndarray, loudness: float) -> np.ndarray:
    """A stem at the loudness (LUFS) it should have in the mix."""
    now = pyloudnorm.Meter(SR).integrated_loudness(x.T)
    return x * 10 ** ((loudness - now) / 20)


def put(bus: np.ndarray, x: np.ndarray, at: float, gain: float = 1.0) -> None:
    i = seconds(at)
    if i < 0:
        x, i = x[..., -i:], 0
    n = min(x.shape[-1], bus.shape[-1] - i)
    if n > 0:
        bus[..., i : i + n] += gain * x[..., :n]


def env(n: int, attack: float, decay: float, power: float = 1.0) -> np.ndarray:
    t = np.arange(n) / SR
    return np.minimum(1.0, t / max(attack, 1e-4)) * np.exp(-t / decay) ** power


# --- sampled instruments -------------------------------------------------------------------------------------------


def play(program: int, notes: list[tuple[float, float, float, int]], length: float, bank: int = 0) -> np.ndarray:
    """Notes as (start, duration, pitch, velocity), in seconds, on one sound-font instrument."""
    synth = fluidsynth.Synth(samplerate=float(SR), gain=0.6)
    synth.setting("synth.reverb.active", 0)
    synth.setting("synth.chorus.active", 0)
    font = synth.sfload(SOUND_FONT)
    channel = 9 if bank == 128 else 0
    synth.program_select(channel, font, bank, program)
    events: list[tuple[int, int, int, int]] = []
    for start, duration, pitch, velocity in notes:
        events.append((seconds(max(0, start)), 1, int(pitch), int(np.clip(velocity, 1, 127))))
        events.append((seconds(max(0, start) + duration), 0, int(pitch), 0))
    events.sort(key=lambda e: (e[0], e[1]))
    parts, now = [], 0
    for when, on, pitch, velocity in [*events, (seconds(length), 0, 0, 0)]:
        if when > now:
            parts.append(synth.get_samples(when - now))
            now = when
        if on:
            synth.noteon(channel, pitch, velocity)
        else:
            synth.noteoff(channel, pitch)
    synth.delete()
    out = np.concatenate(parts).reshape(-1, 2).T.astype(np.float32) / 32768
    return out[:, : seconds(length)]


# --- synthesised instruments ---------------------------------------------------------------------------------------


@cache
def kick(top: float = 190, low: float = 52, decay: float = 0.13, click: float = 0.45) -> np.ndarray:
    n = seconds(0.5)
    t = np.arange(n) / SR
    f = low + (top - low) * np.exp(-t / 0.028)
    body = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t / decay)
    tick = signal.sosfilt(signal.butter(2, 2500, "hp", fs=SR, output="sos"), rng.normal(size=n)) * np.exp(-t / 0.004)
    return np.tanh(1.7 * (body + click * 0.4 * tick)) * np.minimum(1, (n - np.arange(n)) / 800)


@cache
def clap(spread: float = 0.011, decay: float = 0.11) -> np.ndarray:
    n = seconds(0.45)
    out = np.zeros((2, n))
    band = signal.butter(2, [900, 5200], "bp", fs=SR, output="sos")
    for side in range(2):
        for i in range(4):
            burst = signal.sosfilt(band, rng.normal(size=n)) * env(n, 0.0005, decay if i == 3 else 0.007)
            put(out[side], burst, i * spread + side * 0.0013, 0.8 if i < 3 else 1.0)
    return out * 0.7


@cache
def snare(tone: float = 190, decay: float = 0.14) -> np.ndarray:
    n = seconds(0.4)
    t = np.arange(n) / SR
    body = np.sin(2 * np.pi * (tone * t + 14 * np.exp(-t / 0.012) * 0.02)) * np.exp(-t / 0.07)
    wires = signal.sosfilt(signal.butter(2, [1500, 9000], "bp", fs=SR, output="sos"), rng.normal(size=n)) * env(
        n, 0.0005, decay
    )
    return np.tanh(1.4 * (0.75 * body + 0.9 * wires))


def hat(decay: float = 0.03, bright: float = 7500) -> np.ndarray:
    n = seconds(min(0.6, decay * 7))
    metal = sum(
        signal.square(2 * np.pi * f * np.arange(n) / SR + rng.uniform(0, 6))
        for f in (3140, 4210, 5480, 6310, 7990, 9330)
    )
    noise = rng.normal(size=n) * 1.4 + metal * 0.35
    return signal.sosfilt(signal.butter(4, bright, "hp", fs=SR, output="sos"), noise) * env(n, 0.0004, decay) * 0.5


def saw(freq: float, n: int, phase: float = 0.0) -> np.ndarray:
    """A saw wave without aliases (PolyBLEP)."""
    dt = freq / SR
    p = (phase + np.arange(n) * dt) % 1.0
    out = 2 * p - 1
    a, b = p < dt, p > 1 - dt
    x = p[a] / dt
    out[a] -= x + x - x * x - 1
    x = (p[b] - 1) / dt
    out[b] -= x * x + x + x + 1
    return out


def wide_saw(note: float, duration: float, voices: int = 7, detune: float = 0.16, release: float = 0.08) -> np.ndarray:
    n = seconds(duration + release)
    out = np.zeros((2, n))
    for v in range(voices):
        where = (v / (voices - 1) * 2 - 1) if voices > 1 else 0.0
        out += stereo(saw(hz(note + detune * where), n, rng.uniform()), where * 0.85)
    shape = np.minimum(1, np.arange(n) / seconds(0.004)) * np.clip((n - np.arange(n)) / seconds(release), 0, 1)
    return out * shape / voices


@njit(cache=False)
def _filter(x, g, k):  # type: ignore[no-untyped-def]
    out = np.empty_like(x)
    for c in range(x.shape[0]):
        a = b = 0.0
        for i in range(x.shape[1]):
            d = 1.0 / (1.0 + g[i] * (g[i] + k))
            v1 = d * (a + g[i] * (x[c, i] - b))
            v2 = b + g[i] * v1
            a, b = 2 * v1 - a, 2 * v2 - b
            out[c, i] = v2
    return out


def sweep(x: np.ndarray, cutoff: np.ndarray | float, resonance: float = 0.75) -> np.ndarray:
    """A low-pass whose cutoff moves (state variable filter)."""
    x = np.atleast_2d(x).astype(np.float64)
    g = np.tan(np.pi * np.clip(cutoff, 20, SR * 0.45) / SR)
    return _filter(x, np.broadcast_to(g, x.shape[-1:]).astype(np.float64), 1 / resonance)


def duck(length: int, hits: list[float], depth: float = 0.75, back: float = 0.2) -> np.ndarray:
    """The gain that makes room for the kick."""
    gain = np.ones(length)
    t = np.arange(seconds(back * 2.2)) / SR
    dip = 1 - depth * np.exp(-((t / back) ** 1.6) * 2.2) * np.minimum(1, t / 0.003)
    for at in hits:
        i = seconds(at)
        n = min(len(dip), length - i)
        if n > 0:
            gain[i : i + n] = np.minimum(gain[i : i + n], dip[:n])
    return gain


def glue(x: np.ndarray, threshold: float = -14, drive: float = 0.0) -> np.ndarray:
    side = signal.sosfilt(signal.butter(1, 400, "hp", fs=SR, output="sos"), (x[0] - x[1]) / 2)
    x = x + 0.6 * np.stack([side, -side])
    return fx(
        x,
        pb.HighpassFilter(28),
        pb.Compressor(threshold_db=threshold, ratio=2.2, attack_ms=18, release_ms=140),
        pb.Gain(drive),
    )


# --- Beethoven, lo-fi ------------------------------------------------------------------------------------------------


def elise(beats: float = 8) -> np.ndarray:
    beat = 60 / 80
    length = beats * beat + 1.5
    bus = np.zeros((2, seconds(length)))

    def at(b: float) -> float:  # late off-beats
        return (b + (0.05 if b % 1 else 0.0)) * beat

    chords = [
        (0, 2, (45, 60, 64, 67, 71)),
        (2, 2, (40, 56, 62, 66, 71)),
        (4, 2, (45, 55, 60, 64, 71)),
        (6, 2, (40, 56, 62, 64, 71)),
    ]
    keys, bass = [], []
    for start, long, (low, *notes) in chords:
        for i, note in enumerate(notes):
            keys.append((at(start) + i * 0.014, long * beat * 0.94, note, 74 - i * 3))
            keys.append((at(start + 1.5), 0.24, note, 44))
        bass += [(at(start), beat * 1.3, low, 104), (at(start + 1.5), beat * 0.4, low + 7, 84)]
    rhodes = fx(
        play(4, keys, length),
        pb.Chorus(rate_hz=0.7, depth=0.22, mix=0.35),
        pb.HighpassFilter(90),
        pb.LowpassFilter(5200),
    )
    t = np.arange(rhodes.shape[1]) / SR
    rhodes *= np.stack([1 + 0.16 * np.sin(2 * np.pi * 2.67 * t), 1 - 0.16 * np.sin(2 * np.pi * 2.67 * t)])
    bus += level(rhodes, -18)
    bus += level(
        fx(
            play(32, bass, length),
            pb.HighpassFilter(45),
            pb.PeakFilter(700, 5, 0.8),
            pb.LowpassFilter(2200),
            pb.Compressor(-20, 4),
        ),
        -19,
    )

    # E D# E D# E B D C | A . . C E A | B . .
    tune = [
        (0, 76, 1),
        (1, 75, 1),
        (2, 76, 1),
        (3, 75, 1),
        (4, 76, 1),
        (5, 71, 1),
        (6, 74, 1),
        (7, 72, 1),
        (8, 69, 3),
        (11, 60, 1),
        (12, 64, 1),
        (13, 69, 1),
        (14, 71, 3),
    ]
    notes = [(at(u / 2), d * beat / 2 * 1.1, n, 92 if u in (0, 4, 8) else 78) for u, n, d in tune]
    piano = play(0, notes, length) + 0.5 * play(11, [(a, d, n + 12, v - 26) for a, d, n, v in notes], length)
    bus += level(
        fx(piano, pb.Delay(beat * 0.75, 0.22, 0.16), pb.Reverb(0.5, 0.5, 0.2, 0.9), pb.LowpassFilter(7000)), -14.5
    )

    drums = np.zeros_like(bus)
    for b in np.arange(0, beats):
        if b % 2 == 0:
            put(drums, stereo(kick(140, 54, 0.12, 0.2)), at(b), 0.95)
        else:
            put(drums, stereo(snare(180, 0.1)), at(b) + 0.012, 0.5)
        if b % 4 == 2:
            put(drums, stereo(kick(140, 54, 0.12, 0.2)), at(b + 0.5), 0.6)
    for i, b in enumerate(np.arange(0, beats, 0.5)):
        put(drums, stereo(hat(0.024, 6500), 0.25), at(b), 0.13 if i % 2 else 0.2)
    bus += level(fx(drums, pb.LowpassFilter(8200), pb.Bitcrush(12), pb.Reverb(0.2, 0.7, 0.08, 1)), -18)
    # dust of the record
    dust = np.zeros(bus.shape[1])
    dust[rng.integers(0, len(dust), 95)] = rng.uniform(-1, 1, 95) ** 3
    dust = signal.sosfilt(signal.butter(1, [900, 6000], "bp", fs=SR, output="sos"), dust)
    hiss = signal.sosfilt(signal.butter(1, [500, 5000], "bp", fs=SR, output="sos"), rng.normal(size=len(dust))) * 0.008
    bus += level(stereo(dust, -0.2) + stereo(hiss, 0.2), -38)
    # the tape's wow
    n = np.arange(bus.shape[1])
    slow = n + 20 * np.sin(2 * np.pi * 0.62 * n / SR) + 4 * np.sin(2 * np.pi * 5.1 * n / SR)
    bus = np.stack([np.interp(slow, n, c) for c in bus])
    return glue(bus, -16, 2.0)


# --- Mozart, disco ---------------------------------------------------------------------------------------------------

#: The theme in sixteenths: when, which note, how long.
_TURCA = [
    (0, 71, 1), (1, 69, 1), (2, 68, 1), (3, 69, 1), (4, 72, 2), (8, 74, 1), (9, 72, 1), (10, 71, 1), (11, 72, 1),
    (12, 76, 2), (16, 77, 1), (17, 76, 1), (18, 75, 1), (19, 76, 1), (20, 83, 1), (21, 81, 1), (22, 80, 1), (23, 81, 1),
    (24, 83, 1), (25, 81, 1), (26, 80, 1), (27, 81, 1), (28, 84, 4), (32, 81, 2), (34, 84, 2), (36, 83, 2), (38, 81, 2),
    (40, 79, 2), (42, 81, 2), (44, 83, 2), (46, 81, 2), (48, 79, 2), (50, 81, 2), (52, 83, 2), (54, 81, 2), (56, 79, 2),
    (58, 78, 2), (60, 76, 4),
]  # fmt: skip
#: Its chords in beats: from, bass, voicing.
_TURCA_CHORDS = [
    (0, 45, (64, 67, 69, 72)), (3, 41, (64, 65, 69, 72)), (5, 40, (62, 64, 68, 71)), (7, 45, (64, 67, 69, 72)),
    (9, 40, (62, 64, 67, 71)), (11, 36, (64, 67, 71, 72)), (13, 47, (63, 66, 69, 71)), (15, 40, (64, 67, 71, 74)),
    (16, 0, ()),
]  # fmt: skip


def turca() -> np.ndarray:
    beat, beats = 60 / 120, 16
    length = beats * beat + 1.5
    bus = np.zeros((2, seconds(length)))
    bass, chops, pad, stabs = [], [], [], []
    for (start, root, voicing), (stop, *_) in pairwise(_TURCA_CHORDS):
        for i in range((stop - start) * 4):  # octaves in eighths, with a skipping sixteenth
            b = start + i / 4
            if i % 2 == 0 or i % 8 in (3, 5):
                up = 12 if (i // 2) % 2 else 0
                bass.append((b * beat, (0.2 if i % 2 == 0 else 0.1), root + up, 116 if up == 0 else 100))
            if i % 8 in (0, 2, 3, 5, 6):
                chops += [
                    (b * beat + j * 0.004, 0.09 if i % 8 != 6 else 0.2, n, (100, 0, 74, 94, 0, 82, 104)[i % 8] - 5 * j)
                    for j, n in enumerate(voicing)
                ]
        pad += [(start * beat, (stop - start) * beat * 0.97, n + 12, 88) for n in voicing]
        stabs += [(start * beat, 0.24, n, 112) for n in (*voicing[:3], voicing[0] + 12)]
    lead = [(u * beat / 4, d * beat / 4 * (0.9 if d == 1 else 0.8), n, 116 if u % 4 == 0 else 98) for u, n, d in _TURCA]

    kicks = [b * beat for b in range(beats)]
    room = duck(bus.shape[1], kicks, 0.42, 0.13)
    low = fx(
        play(36, bass, length) * 0.5 + play(38, bass, length) * 0.55,
        pb.HighpassFilter(55),
        pb.PeakFilter(900, 5, 0.8),
        pb.LowpassFilter(4200),
        pb.Compressor(-22, 5, 4, 80),
    )
    bus += level(low, -17) * room
    bus += level(
        fx(
            play(27, chops, length),
            pb.HighpassFilter(280),
            pb.Phaser(0.5, 0.45, 1500, 0.2, 0.4),
            pb.Compressor(-22, 4, 3, 70),
        )
        * np.array([[1.3], [0.6]]),
        -20,
    )
    bus += (
        level(
            fx(
                play(48, pad, length),
                pb.HighpassFilter(420),
                pb.HighShelfFilter(6000, 3),
                pb.Reverb(0.5, 0.4, 0.2, 0.95),
            ),
            -22.5,
        )
        * room
    )
    bus += level(
        fx(play(61, stabs, length), pb.HighpassFilter(240), pb.Distortion(5), pb.Reverb(0.32, 0.5, 0.16, 0.9)), -21
    )

    # the tune: piano, an octave of synthesised strings, brass when it opens up
    synth = np.zeros_like(bus)
    for a, d, n, v in lead:
        put(synth, sweep(wide_saw(n, d, 7, 0.12, 0.05), 5200.0, 0.8), a, v / 127)
        put(synth, sweep(wide_saw(n - 12, d, 5, 0.1, 0.05), 3000.0, 0.8), a, 0.5 * v / 127)
    piano = play(1, [(a, d, n, v) for a, d, n, v in lead] + [(a, d, n + 12, v - 16) for a, d, n, v in lead], length)
    brass = play(56, [(a, d, n, v) for a, d, n, v in lead if a >= 28 * beat / 4], length)
    shine = [
        pb.HighpassFilter(300),
        pb.Compressor(-20, 3, 3, 80),
        pb.Delay(beat * 0.75, 0.18, 0.12),
        pb.Reverb(0.35, 0.5, 0.14, 0.9),
    ]
    bus += level(fx(level(piano, -16) + level(synth, -18.5) + level(brass, -22), *shine), -13.5)

    drums = np.zeros_like(bus)
    for b in range(beats):
        put(drums, stereo(kick()), b * beat, 1.0)
        put(drums, stereo(hat(0.085, 7000), 0.2), (b + 0.5) * beat, 0.36)
        if b % 2 == 1:
            put(drums, clap(), b * beat, 0.62)
            put(drums, stereo(snare(210, 0.1)), b * beat, 0.3)
    for i in range(beats * 4):
        put(
            drums,
            stereo(hat(0.018, 8800), -0.25),
            i * beat / 4 + (0.006 if i % 2 else 0),
            (0.17, 0.08, 0.13, 0.1)[i % 4],
        )
        if i % 16 in (3, 6, 11, 14):  # a tambourine
            put(drums, stereo(hat(0.05, 9500), 0.6), i * beat / 4, 0.16)
    congas = [
        (b * beat, 0.2, n, v)
        for o in range(0, beats, 2)
        for b, n, v in [(o + 0.75, 63, 88), (o + 1, 64, 70), (o + 1.25, 63, 72), (o + 1.75, 62, 94)]
    ]
    drums += play(0, congas, length, bank=128) * np.array([[0.4], [0.9]]) * 0.5
    crash = play(0, [(0, 2.0, 49, 112)], length, bank=128)
    bus += level(fx(drums, pb.Compressor(-12, 3, 8, 90), pb.Reverb(0.18, 0.6, 0.06, 1)), -15) + crash * 0.35
    return glue(bus, -13, 1.5)


# --- Grieg, for a big room -------------------------------------------------------------------------------------------

#: One bar each, in eighths: the tune twice through its first half, then the half on the dominant that pushes upwards.
_KING = {
    1: [(0, 57), (1, 59), (2, 60), (3, 62), (4, 64), (5, 60), (6, 64)],
    2: [(0, 63), (1, 59), (2, 63), (4, 62), (5, 58), (6, 62)],
    3: [(0, 57), (1, 59), (2, 60), (3, 62), (4, 64), (5, 60), (6, 64), (7, 69)],
    4: [(0, 67), (1, 64), (2, 60), (3, 64), (4, 67)],
    5: [(0, 64), (1, 66), (2, 68), (3, 69), (4, 71), (5, 68), (6, 71)],
    6: [(0, 72), (1, 68), (2, 72), (4, 71), (5, 68), (6, 71), (7, 74)],
}
#: Chords per half bar: bass, voicing.
_KING_CHORDS = {
    1: [(45, (57, 60, 64)), (45, (57, 60, 64))],
    2: [(47, (59, 63, 66)), (46, (58, 62, 65))],
    3: [(45, (57, 60, 64)), (45, (57, 60, 64))],
    4: [(48, (55, 60, 64)), (43, (55, 59, 62))],
    5: [(40, (56, 59, 64)), (40, (56, 59, 64))],
    6: [(40, (56, 60, 64)), (40, (56, 62, 64))],
}


def king(bars: int = 10) -> np.ndarray:
    """Four bars with a beat, two that hold back and rise, four with everything."""
    beat = 60 / 128
    bar, eighth = 4 * beat, beat / 2
    length = bars * bar + 2.0
    n = seconds(length)
    pads, lead, drums, low = (np.zeros((2, n)) for _ in range(4))
    pizz, deep, brass, high, timpani, choir = [], [], [], [], [], []
    kicks: list[float] = []

    for k in range(bars):
        part = (1, 2, 3, 4, 5, 6, 1, 2, 3, 4)[k]
        quiet, full, o = k in (4, 5), k >= 6, k * bar
        up = 12 if k < 6 else 24
        for u, note in _KING[part]:
            a, long = o + u * eighth, eighth * 0.8
            last = u == max(q for q, _ in _KING[part])
            v = 118 if u % 2 == 0 else 100
            pizz += [(a, long, note + up, v), (a, long, note + up - 12, v - 8)]
            deep += [(a, long, note, v), (a, long, note - 12, v - 10)]
            if full or quiet:
                high.append((a, long, note + 24, v - 14))
            if full:
                brass += [(a, long * (2.2 if last else 1), note + 12, 120), (a, long * (2.2 if last else 1), note, 120)]
            for shift, gain in (
                [(12, 0.5), (0, 0.35)] if k < 4 else [(12, 0.3)] if quiet else [(24, 0.5), (12, 0.62), (0, 0.35)]
            ):
                tone = wide_saw(note + shift, long, 7 if full else 5, 0.14, 0.07)
                put(
                    lead,
                    sweep(tone, 1200 + 7500 * np.exp(-np.arange(tone.shape[1]) / SR / 0.13), 0.9),
                    a,
                    gain * v / 127,
                )
        for h, (root, voicing) in enumerate(_KING_CHORDS[part]):
            a = o + h * 2 * beat
            choir += [(a, 2 * beat * 0.98, m + 12, 96 if full else 70) for m in voicing]
            for i in range(4):
                if quiet and i % 2 and k == 4:
                    continue
                for m in (*voicing, voicing[0] + 12, *([voicing[1] + 12, voicing[2] + 12] if full else [])):
                    put(pads, wide_saw(m, eighth * 0.85), a + i * eighth, 0.28)
            for i in range(4):
                m = seconds(eighth)
                t = np.arange(m) / SR
                f = hz(root - 12 + (12 if i == 3 else 0))
                sub = np.sin(2 * np.pi * 2 * f * t) * 0.8 + np.sin(2 * np.pi * f * t) * 0.35
                growl = sweep(saw(hz(root), m) + saw(hz(root + 0.1), m, 0.4), 420 + 2600 * np.exp(-t / 0.1))[0] * 0.5
                shape = np.minimum(1, t / 0.004) * np.clip((m - np.arange(m)) / 500, 0, 1)
                put(low, stereo((sub + growl) * shape), a + i * eighth, 0.3 if quiet else 0.62)
            timpani += [(a, 0.6, root, 116), (a + 1.5 * beat, 0.4, root, 92)]
        for b in range(4):
            if not quiet:
                kicks.append(o + b * beat)
                put(drums, stereo(kick(230, 50, 0.15, 0.6)), o + b * beat, 1.05)
                put(drums, stereo(hat(0.10, 7200), 0.15), o + (b + 0.5) * beat, 0.42 if full else 0.28)
                if b % 2:
                    put(drums, clap(0.009, 0.14), o + b * beat, 0.8)
                    put(drums, stereo(snare(200, 0.16)), o + b * beat, 0.55 if full else 0.3)
        if not quiet:
            for i in range(16):
                put(drums, stereo(hat(0.016, 9000), -0.3 if i % 2 else 0.3), o + i * beat / 4, 0.13 if i % 4 else 0.05)
        else:  # the roll that leads to the drop: eighths, then sixteenths
            steps = 8 if k == 4 else 16
            for i in range(steps):
                b = i * 4 / steps
                if k == 5 and b >= 3.5:
                    break
                grow = (k - 4 + b / 4) / 2
                put(drums, stereo(snare(200 + 90 * grow, 0.07)), o + b * beat, 0.12 + 0.42 * grow)

    gate = duck(n, kicks, 0.8, 0.19)
    cut = np.full(n, 3600.0)
    a, b = seconds(4 * bar), seconds(6 * bar)
    cut[a:b] = 420 * (6000 / 420) ** (np.linspace(0, 1, b - a) ** 1.4)
    cut[b:] = 9500
    pads = fx(
        sweep(pads, cut, 0.9) * gate,
        pb.HighpassFilter(170),
        pb.Chorus(0.5, 0.18, 7, 0, 0.3),
        pb.Reverb(0.6, 0.4, 0.2, 0.95, 1.0),
    )
    lead = fx(
        lead * (0.5 + 0.5 * gate),
        pb.HighpassFilter(250),
        pb.Delay(beat * 0.75, 0.22, 0.12),
        pb.Reverb(0.6, 0.4, 0.2, 0.9),
        pb.Compressor(-18, 3),
    )
    low = fx(low * duck(n, kicks, 0.9, 0.17), pb.Compressor(-14, 3), pb.HighpassFilter(42))
    drums = fx(drums, pb.Compressor(-10, 3, 10, 80), pb.Reverb(0.35, 0.6, 0.07, 1))
    for where, gain in [(0, 0.5), (6, 0.8), (8, 0.4)]:
        put(drums, play(0, [(0, 2.4, 49, 118), (0, 2.4, 57, 100)], 2.6, bank=128), where * bar, gain)
    hall = pb.Reverb(0.7, 0.35, 0.28, 0.9, 1.0)
    plucked = fx(
        play(45, pizz, length) + 0.6 * play(43, deep, length) + 0.7 * play(70, deep, length),
        pb.HighpassFilter(70),
        pb.Compressor(-20, 3),
        hall,
    )
    horns = fx(
        play(61, brass, length) + play(57, brass, length),
        pb.HighpassFilter(120),
        pb.Distortion(4),
        pb.Compressor(-18, 3),
        hall,
    )
    flutes = fx(play(72, high, length) + play(9, high, length), pb.HighpassFilter(500), hall)
    voices = fx(play(48, choir, length) + 0.6 * play(52, choir, length), pb.HighpassFilter(250), hall) * (
        0.35 + 0.65 * gate
    )
    drum = fx(play(47, timpani, length), hall)

    bus = level(pads, -17.5) + level(lead, -15.5) + level(low, -17) + level(drums, -14.5)
    bus += level(plucked, -17) + level(horns, -17) + level(flutes, -23) + level(voices, -21) + level(drum, -23)
    # the noise that rises before the drop, and the blow when it lands
    m = b - a
    rise = rng.normal(size=(2, m)) * np.linspace(0, 1, m) ** 2.2
    silence = np.ones(m)
    silence[-seconds(beat / 2) :] = np.linspace(1, 0, seconds(beat / 2)) ** 2
    bus[:, a:b] += fx(sweep(rise, 300 * 40 ** np.linspace(0, 1, m), 2.2), pb.HighpassFilter(500)) * 0.16 * silence
    t = np.arange(seconds(2)) / SR
    boom = np.sin(2 * np.pi * np.cumsum(38 + 70 * np.exp(-t / 0.09)) / SR) * np.exp(-t / 0.55)
    put(bus, stereo(np.tanh(1.5 * boom)), 6 * bar, 0.3)
    return glue(bus, -12, 1.0)


if __name__ == "__main__":
    import sys
    from pathlib import Path

    import soundfile as sf

    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    for make in (elise, turca, king):
        x = make()
        sf.write(out / f"{make.__name__}.wav", x.T, SR, subtype="FLOAT")
        print(make.__name__, x.shape[1] / SR, "peak", np.abs(x).max().round(2), "rms", np.sqrt((x**2).mean()).round(3))
