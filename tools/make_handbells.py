# SPDX-FileCopyrightText: 2026 John Cornelison for Vashon Software
# SPDX-License-Identifier: MIT
"""Make sounds/winter/handbells.wav: carolers' handbells, a short peal then a shake

python tools/make_handbells.py
22050 Hz mono 16-bit, for the winter theme's BEAM_SOUNDS.
"""
import math
import random
import struct
import wave
from pathlib import Path

RATE = 22050
OUT = Path(__file__).resolve().parent.parent / "sounds" / "winter" / "handbells.wav"
# a handbell: fundamental & its twelfth (3x) strongest, a few inharmonic partials
PARTIALS = ((1.0, 1.0, 1.6), (3.0, 0.45, 0.9), (4.2, 0.18, 0.5), (5.4, 0.1, 0.3))  # ratio, level, decay s

NOTES = {"C5": 523.25, "D5": 587.33, "E5": 659.26, "G5": 783.99, "C6": 1046.5}
# (start s, note, strength): a peal down the scale, then one bell shaken
STRIKES = [(0.0, "G5", 1.0), (0.25, "E5", 0.9), (0.5, "D5", 0.9), (0.75, "C5", 1.0)]
STRIKES += [(1.25 + i * 0.16, "C6", 0.7 if i % 2 else 0.9) for i in range(6)]
LENGTH = 3.2  # seconds


def main():
    random.seed(4)
    samples = [0.0] * int(RATE * LENGTH)
    for start, name, strength in STRIKES:
        f = NOTES[name] * random.uniform(0.998, 1.002)
        first = int(start * RATE)
        for i in range(first, len(samples)):
            t = (i - first) / RATE
            attack = min(1.0, t / 0.003)
            v = 0.0
            for ratio, level, decay in PARTIALS:
                v += level * math.exp(-t / decay) * math.sin(2 * math.pi * f * ratio * t)
            samples[i] += strength * attack * v
    peak = max(abs(s) for s in samples)
    fade = int(0.3 * RATE)
    for i in range(fade):  # fade the last 0.3 s to silence
        samples[-1 - i] *= i / fade
    with wave.open(str(OUT), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(b"".join(struct.pack("<h", int(28000 * s / peak)) for s in samples))
    print(OUT, "{:.0f} KB".format(OUT.stat().st_size / 1024))


if __name__ == "__main__":
    main()
