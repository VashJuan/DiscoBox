# SPDX-FileCopyrightText: 2026 John Cornelison for Vashon Software
# SPDX-License-Identifier: MIT

"""Try door sounds that might replace the creak: no accelerometer, lights or servo

To run: copy this file to the board as code.py (it runs instead of main.py).
Delete code.py from the board to go back to the normal show.

With a serial console connected it waits for a sound's number (1-21, then Enter);
otherwise it plays each sound in turn over a song turned down as the show ducks it, so they
can be judged outdoors against the music. All are synthesized (no sound files)
and sit above ~300 Hz, where the transducer is loud. Beeps first tell which:
  1 beep:  squeak   - a high hinge "eeek", rising
  2 beeps: doorbell - "ding-dong"
  3 beeps: boing    - cartoon spring
  4 beeps: ta-da    - quick fanfare
  5 beeps: cuckoo   - cuckoo clock call
  6 beeps: laser    - "pew pew pew"      (6-8 are the chimes in creak.py)
  7 beeps: frog     - "ribbit"
  8 beeps: saucer   - flying saucer warble
Halloween chimes (creak.py):
  9 beeps: ghost    - "woooOOOooo"
  10 beeps: howl    - wolf howl
  11 beeps: bats    - high chirps
  12 beeps: organ   - Toccata in D minor
  13 beeps: recordings - every WAV chime of the theme found in sounds/
Thanksgiving chimes (creak.py):
  14 beeps: gobble  - turkey
  15 beeps: geese   - honking south
  16 beeps: patter  - rain on the mailbox
  17 beeps: wind    - a gust past the box
  18 beeps: thunder - crack & rumble (the show also flashes the lights)
Winter chimes (creak.py):
  19 beeps: sleigh bells - a jingling shake
  20 beeps: handbells    - a peal of eight rung down the scale
  21 beeps: amen         - church organ "Amen" (F major to C major)
"""

import array
import math
import sys
import time

import board
from digitalio import DigitalInOut
import supervisor
import synthio

import creak
import sound
from config import mp3files

WITH_SONG = True  # False to hear the sounds on their own
LEVEL = 0.8  # mixer volume of the sounds
PAUSE = 3  # seconds between sounds


def wave(shape):
    """64-sample waveform from shape(phase 0..1) -> -1..1"""
    return array.array("h", [int(30000 * shape(i / 64)) for i in range(64)])


SINE = wave(lambda p: math.sin(2 * math.pi * p))
TRIANGLE = wave(lambda p: 1 - 4 * abs(p - 0.5))
SQUARE = wave(lambda p: 1 if p < 0.5 else -1)
SAW = wave(lambda p: 1 - 2 * p)
# a few harmonics, for a brighter bell than a pure sine
BELL = wave(
    lambda p: (
        math.sin(2 * math.pi * p)
        + 0.5 * math.sin(4 * math.pi * p)
        + 0.25 * math.sin(6 * math.pi * p)
    ) / 1.75
)
RAMP_UP = array.array("h", [0, 32767])  # LFO shape: 0 to 1 once

# power the speaker amplifier
external_power = DigitalInOut(board.EXTERNAL_POWER)
external_power.switch_to_output(value=True)

audio, mixer = sound.setup_audio(test_clips=False)
synth = synthio.Synthesizer(
    channel_count=sound.MIXER_CHANNELS, sample_rate=sound.MIXER_SAMPLE_RATE
)
mixer.voice[1].play(synth)
mixer.voice[1].level = LEVEL
beep = sound.make_sine_wave_sample(440, 0.5)
song = None
decoder = sound.open_song_decoder() if WITH_SONG else None


def keep_song_playing():
    global song
    if WITH_SONG and (song is None or not song.playing):
        song = sound.play_song(audio, mixer, decoder, mp3files[0])
        mixer.voice[0].level = sound.DUCKED_LEVEL


def beeps(count):
    for _ in range(count):
        mixer.voice[2].play(beep, loop=True)
        time.sleep(0.15)
        mixer.voice[2].stop()
        time.sleep(0.15)
    time.sleep(0.5)


def play(note, seconds):
    synth.press(note)
    time.sleep(seconds)
    synth.release(note)


def squeak():
    # rasp clicks like the creak, but up where the transducer is loud
    clicks = array.array("h", [32767, 20000, 0, 0, 0, 0])
    note = synthio.Note(
        frequency=700,
        waveform=SAW,
        amplitude=synthio.LFO(waveform=clicks, rate=22, interpolate=False),
        bend=synthio.LFO(waveform=RAMP_UP, rate=1 / 0.7, scale=0.8, once=True),
    )
    play(note, 0.7)


def doorbell():
    ring = synthio.Envelope(
        attack_time=0.005, decay_time=1.2, sustain_level=0, release_time=0.3
    )
    ding = synthio.Note(frequency=659, waveform=BELL, envelope=ring)  # E5
    dong = synthio.Note(frequency=523, waveform=BELL, envelope=ring)  # C5
    synth.press(ding)
    time.sleep(0.5)
    synth.press(dong)
    time.sleep(1.5)
    synth.release_all()


def boing():
    wobble = synthio.LFO(rate=14, scale=0.2)  # octaves
    note = synthio.Note(
        frequency=392,
        waveform=TRIANGLE,
        bend=wobble,
        envelope=synthio.Envelope(
            attack_time=0.005, decay_time=1.0, sustain_level=0, release_time=0.1
        ),
    )
    synth.press(note)
    start = time.monotonic()
    while (elapsed := time.monotonic() - start) < 1.0:
        wobble.scale = 0.2 * (1 - elapsed)  # the spring settles
        time.sleep(0.02)
    synth.release(note)


def ta_da():
    for frequency in (523, 659, 784):  # C5 E5 G5
        play(synthio.Note(frequency=frequency, waveform=SQUARE), 0.09)
    play(
        synthio.Note(
            frequency=1047,  # C6
            waveform=SQUARE,
            envelope=synthio.Envelope(
                attack_time=0.01, decay_time=0.6, sustain_level=0.3,
                release_time=0.2,
            ),
        ),
        0.7,
    )


def cuckoo():
    for _ in range(2):
        play(synthio.Note(frequency=784, waveform=TRIANGLE), 0.22)  # G5
        time.sleep(0.05)
        play(synthio.Note(frequency=622, waveform=TRIANGLE), 0.35)  # E flat 5
        time.sleep(0.3)


def chime(kind):
    """Play one of creak.py's chimes, exactly as the show does"""
    sound_effect = kind(synth)
    sound_effect.play()
    while sound_effect.update():
        time.sleep(0.01)
    time.sleep(0.5)  # let it ring out


def laser():
    chime(creak.Laser)


def frog():
    chime(creak.Frog)


def saucer():
    chime(creak.Saucer)


def ghost():
    chime(creak.Ghost)


def howl():
    chime(creak.Howl)


def bats():
    chime(creak.Bats)


def organ():
    chime(creak.Organ)


def gobble():
    chime(creak.Gobble)


def geese():
    chime(creak.Geese)


def patter():
    chime(creak.Patter)


def wind():
    chime(creak.Wind)


def thunder():
    chime(creak.Thunder)


def sleigh_bells():
    chime(creak.SleighBells)


def handbells():
    chime(creak.Handbells)


def amen():
    chime(creak.Amen)


def recordings():
    """Each recorded chime of the theme that is on the board"""
    for recording in creak.make_chimes(synth, mixer.voice[3]):
        if isinstance(recording, creak.Recording):
            print(" ", recording.path)
            recording.play()
            while recording.update():
                time.sleep(0.01)
            time.sleep(0.5)


SOUNDS = [
    squeak, doorbell, boing, ta_da, cuckoo, laser, frog, saucer,
    ghost, howl, bats, organ, recordings,
    gobble, geese, patter, wind, thunder,
    sleigh_bells, handbells, amen,
]


def play_sound(number):
    effect = SOUNDS[number - 1]
    print(number, effect.__name__)
    beeps(number)
    effect()


if supervisor.runtime.serial_connected:
    # on demand: type a sound's number (1-21) and Enter in the serial console
    print("Type 1-21 and Enter to play a sound")
    line = ""
    while True:
        keep_song_playing()
        if supervisor.runtime.serial_bytes_available:
            char = sys.stdin.read(1)
            if char in "\r\n":
                if line.isdigit() and 1 <= int(line) <= len(SOUNDS):
                    play_sound(int(line))
                line = ""
            else:
                line += char
        time.sleep(0.05)

while True:
    for number in range(1, len(SOUNDS) + 1):
        keep_song_playing()
        play_sound(number)
        time.sleep(PAUSE)
