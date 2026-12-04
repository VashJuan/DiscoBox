# SPDX-FileCopyrightText: 2026 John Cornelison for Vashon Software
# SPDX-License-Identifier: MIT

"""Door sounds: a jingle when the door moves, a doorbell or boing when still

The Feather is mounted on the door, so the accelerometer sees the direction of
gravity turn as the door swings.
- Jingle: when the door moves, the theme's DOOR_SOUND (winter: 3 s of sleigh
  bells) plays once; it plays again only after the door has been still.
  Themes with DOOR_SOUND = None stay quiet. (The hinge squeak that followed the
  door's angle was dropped 2026-12-04: on the mailbox it was a stuttering whine.)
- Chimes: while the door stays still, every 30-50 seconds one of the theme's
  chimes (CHIMES in themes/*.py): a doorbell "ding-dong", a cartoon "boing", a
  laser "pew pew pew", a frog "ribbit", a flying saucer; for Halloween a ghost,
  a wolf howl, bats, a spooky organ, or a recorded WAV (evil laugh, cries);
  for Thanksgiving a turkey gobble, geese, rain patter, wind or thunder;
  for winter sleigh bells, a handbell peal, an organ "Amen" or wind.
"""

import array
import math
import random
import time

import audiocore
import synthio

from config import verbose, sound_dir, theme_settings, volume
from sound import MIXER_SAMPLE_RATE, MIXER_CHANNELS

# Tuning: degrees per second of door swing
QUIET_SPEED = 20  # slower than this is still (accelerometer noise ~5 deg/s)
MOVE_SPEED = 40  # faster than this starts the door jingle
MEASURE_EVERY = 0.08  # seconds between speed measurements
SMOOTHING = 0.3  # 0..1, how much each accelerometer reading moves the average

# Chimes while the door is still
CHIME_GAP = (30, 50)  # seconds of stillness before each chime
CHIME_LEVEL = 0.8
RECORDING_LEVEL = 1.0 * volume  # mixer volume of recorded (WAV) chimes


def map_range(s, a1, a2, b1, b2):
    """Like Arduino map(), but clamped to b1..b2 (whistle.py uses it too)"""
    s = min(max(s, a1), a2)
    return b1 + ((s - a1) * (b2 - b1) / (a2 - a1))


def wave(shape):
    """64-sample waveform from shape(phase 0..1) -> -1..1"""
    return array.array("h", [int(30000 * shape(i / 64)) for i in range(64)])


SAW = wave(lambda p: 1 - 2 * p)  # bright & buzzy
TRIANGLE = wave(lambda p: 1 - 4 * abs(p - 0.5))
SINE = wave(lambda p: math.sin(2 * math.pi * p))
# a sine with a little 3rd harmonic: a hollow "oooh"
HOLLOW = wave(
    lambda p: (math.sin(2 * math.pi * p) + 0.3 * math.sin(6 * math.pi * p)) / 1.3
)
# pipe organ: a few drawbar-like harmonics
ORGAN = wave(
    lambda p: (
        math.sin(2 * math.pi * p)
        + 0.6 * math.sin(4 * math.pi * p)
        + 0.3 * math.sin(6 * math.pi * p)
        + 0.2 * math.sin(8 * math.pi * p)
    ) / 2.1
)
SQUARE = wave(lambda p: 1 if p < 0.5 else -1)
RAMP_UP = array.array("h", [0, 32767])  # LFO shape: 0 to 1 once
CROAK = array.array("h", [32767, 32767, 32767, 0])  # mostly on: a loud rasp
# a few harmonics, for a brighter bell than a pure sine
BELL = wave(
    lambda p: (
        math.sin(2 * math.pi * p)
        + 0.5 * math.sin(4 * math.pi * p)
        + 0.25 * math.sin(6 * math.pi * p)
    ) / 1.75
)


class Doorbell:
    """Ding-dong: E5 then C5, ringing out"""

    def __init__(self, synth):
        self.synth = synth
        ring = synthio.Envelope(
            attack_time=0.005, decay_time=1.2, sustain_level=0, release_time=0.3
        )
        self.ding = synthio.Note(
            frequency=659, waveform=BELL, envelope=ring, amplitude=CHIME_LEVEL
        )
        self.dong = synthio.Note(
            frequency=523, waveform=BELL, envelope=ring, amplitude=CHIME_LEVEL
        )
        self.start = None

    def play(self):
        self.start = time.monotonic()
        self.synth.press(self.ding)

    def update(self):
        """Returns False once finished"""
        elapsed = time.monotonic() - self.start
        if elapsed >= 2.0:
            self.synth.release((self.ding, self.dong))
            return False
        if elapsed >= 0.5 and self.dong not in self.synth.pressed:
            self.synth.press(self.dong)
        return True


class Boing:
    """Cartoon spring: a wobbling tone that settles"""

    def __init__(self, synth):
        self.synth = synth
        self.wobble = synthio.LFO(rate=14, scale=0.2)  # octaves
        self.note = synthio.Note(
            frequency=392,
            waveform=TRIANGLE,
            bend=self.wobble,
            amplitude=CHIME_LEVEL,
            envelope=synthio.Envelope(
                attack_time=0.005, decay_time=1.0, sustain_level=0, release_time=0.1
            ),
        )
        self.start = None

    def play(self):
        self.start = time.monotonic()
        self.wobble.scale = 0.2
        self.synth.press(self.note)

    def update(self):
        """Returns False once finished"""
        elapsed = time.monotonic() - self.start
        if elapsed >= 1.0:
            self.synth.release(self.note)
            return False
        self.wobble.scale = 0.2 * (1 - elapsed)  # the spring settles
        return True


class Repeats:
    """A short sound played a few times; subclasses make each note"""

    COUNT = 3
    EVERY = 0.2  # seconds from one to the next
    TAIL = 0.3  # seconds after the last one before finishing

    def __init__(self, synth):
        self.synth = synth
        self.note = None
        self.start = None
        self.played = 0

    def make_note(self):
        raise NotImplementedError

    def play(self):
        self.start = time.monotonic()
        self.played = 0
        self.update()

    def update(self):
        """Returns False once finished"""
        elapsed = time.monotonic() - self.start
        if elapsed >= self.EVERY * (self.COUNT - 1) + self.TAIL:
            self.synth.release(self.note)
            return False
        if self.played < self.COUNT and elapsed >= self.EVERY * self.played:
            if self.note:
                self.synth.release(self.note)
            # a fresh note each time, so its one-shot sweep starts over
            self.note = self.make_note()
            self.synth.press(self.note)
            self.played += 1
        return True


class Laser(Repeats):
    """Pew pew pew: three quick zaps, each falling two octaves"""

    def make_note(self):
        return synthio.Note(
            frequency=1800,
            waveform=SQUARE,
            amplitude=CHIME_LEVEL,
            bend=synthio.LFO(waveform=RAMP_UP, rate=1 / 0.15, scale=-2, once=True),
            envelope=synthio.Envelope(
                attack_time=0.002, decay_time=0.15, sustain_level=0, release_time=0.05
            ),
        )


class Frog(Repeats):
    """Ribbit: two raspy croaks that rise a little"""

    COUNT = 2
    EVERY = 0.35
    TAIL = 0.3

    def make_note(self):
        # each croak holds until the next starts (or the tail ends)
        return synthio.Note(
            frequency=500,
            waveform=SQUARE,
            amplitude=synthio.LFO(
                waveform=CROAK, rate=30, scale=1, interpolate=False
            ),
            bend=synthio.LFO(waveform=RAMP_UP, rate=1 / 0.3, scale=0.5, once=True),
            envelope=synthio.Envelope(
                attack_time=0.01, decay_time=0.1, sustain_level=0.9, release_time=0.05
            ),
        )


class Saucer:
    """Flying saucer: a warbling tone that climbs, then fades away"""

    def __init__(self, synth):
        self.synth = synth
        self.note = synthio.Note(
            frequency=500,
            waveform=TRIANGLE,
            bend=synthio.LFO(rate=8, scale=0.12),  # octaves
            amplitude=CHIME_LEVEL,
            envelope=synthio.Envelope(
                attack_time=0.3, decay_time=0.1, sustain_level=1, release_time=0.5
            ),
        )
        self.start = None

    def play(self):
        self.start = time.monotonic()
        self.note.frequency = 500
        self.synth.press(self.note)

    def update(self):
        """Returns False once finished"""
        elapsed = time.monotonic() - self.start
        if elapsed >= 1.5:
            self.synth.release(self.note)  # fades out over 0.5 s
            return False
        self.note.frequency = 500 * 2**elapsed  # up 1.5 octaves
        return True


def glide_through(points, elapsed):
    """Hz at elapsed seconds along points ((seconds, Hz), ...)"""
    for (t1, hz1), (t2, hz2) in zip(points, points[1:]):
        if elapsed < t2:
            # glide evenly in pitch (octaves), not in Hz
            return hz1 * (hz2 / hz1) ** ((elapsed - t1) / (t2 - t1))
    return points[-1][1]


class Glide:
    """One note gliding through PATH ((seconds, Hz), ...), with a wobble"""

    WAVE = SINE
    PATH = ((0, 440), (1, 440))
    WOBBLE = (5, 0.03)  # rate (Hz) & depth (octaves)
    ENVELOPE = (0.2, 0.4)  # attack & release, seconds

    def __init__(self, synth):
        self.synth = synth
        self.note = synthio.Note(
            frequency=self.PATH[0][1],
            waveform=self.WAVE,
            bend=synthio.LFO(rate=self.WOBBLE[0], scale=self.WOBBLE[1]),
            amplitude=CHIME_LEVEL,
            envelope=synthio.Envelope(
                attack_time=self.ENVELOPE[0],
                decay_time=0.1,
                sustain_level=1,
                release_time=self.ENVELOPE[1],
            ),
        )
        self.start = None

    def play(self):
        self.start = time.monotonic()
        self.note.frequency = self.PATH[0][1]
        self.synth.press(self.note)

    def update(self):
        """Returns False once finished"""
        elapsed = time.monotonic() - self.start
        if elapsed >= self.PATH[-1][0]:
            self.synth.release(self.note)  # fades over the release time
            return False
        self.note.frequency = glide_through(self.PATH, elapsed)
        return True


class Ghost(Glide):
    """Ghost: a hollow "woooOOOooo" that swells and sinks"""

    WAVE = HOLLOW
    PATH = ((0, 450), (1.0, 700), (2.4, 380))
    WOBBLE = (4.5, 0.04)
    ENVELOPE = (0.5, 0.7)


class Howl(Glide):
    """Wolf howl: slides up, holds with a wobble, falls away"""

    WAVE = TRIANGLE
    PATH = ((0, 480), (0.5, 1000), (1.5, 950), (2.3, 650))
    WOBBLE = (6, 0.025)
    ENVELOPE = (0.15, 0.5)


class Bats(Repeats):
    """Bats: quick high chirps"""

    COUNT = 6
    EVERY = 0.09
    TAIL = 0.2

    def make_note(self):
        return synthio.Note(
            frequency=random.uniform(3200, 4200),
            waveform=TRIANGLE,
            amplitude=CHIME_LEVEL,
            bend=synthio.LFO(waveform=RAMP_UP, rate=1 / 0.05, scale=-0.6, once=True),
            envelope=synthio.Envelope(
                attack_time=0.002, decay_time=0.05, sustain_level=0, release_time=0.02
            ),
        )


class Organ:
    """Spooky organ: the opening of Bach's Toccata in D minor, ending on a chord"""

    # (Hz, start, seconds)
    SCORE = (
        (880, 0, 0.12),  # A5
        (784, 0.12, 0.08),  # G5
        (880, 0.2, 0.6),  # A5
        (784, 0.9, 0.12),  # G5
        (698, 1.02, 0.12),  # F5
        (659, 1.14, 0.12),  # E5
        (587, 1.26, 0.12),  # D5
        (554, 1.38, 0.3),  # C sharp 5
        (587, 1.7, 1.3),  # D minor chord: D5,
        (698, 1.7, 1.3),  # F5,
        (880, 1.7, 1.3),  # A5
    )
    LENGTH = 3.0  # seconds, the last notes' end

    def __init__(self, synth):
        self.synth = synth
        envelope = synthio.Envelope(
            attack_time=0.01, decay_time=0.1, sustain_level=0.9, release_time=0.15
        )
        self.notes = [
            synthio.Note(
                frequency=hz,
                waveform=ORGAN,
                envelope=envelope,
                amplitude=CHIME_LEVEL * 0.45,  # up to 3 at once
            )
            for hz, _, _ in self.SCORE
        ]
        self.start = None

    def play(self):
        self.start = time.monotonic()
        self.update()

    def update(self):
        """Returns False once finished"""
        elapsed = time.monotonic() - self.start
        for note, (_, start, length) in zip(self.notes, self.SCORE):
            if elapsed >= start + length:
                self.synth.release(note)
            elif elapsed >= start and note not in self.synth.pressed:
                self.synth.press(note)
        return elapsed < self.LENGTH


# Thanksgiving & Pacific Northwest weather

# random samples: played slowly a low rumble, quickly a hiss
random.seed(1)
NOISE = array.array("h", [random.randint(-30000, 30000) for _ in range(512)])
random.seed(time.monotonic_ns())  # CircuitPython's seed() needs a value
# LFO shape for thunder: uneven swells between 0.3 and 1
RUMBLE = array.array("h", [32767, 12000, 26000, 9800, 30000, 16000, 22000, 10000])


class Gobble(Repeats):
    """Turkey gobble: two gargling bursts, each falling in pitch"""

    COUNT = 2
    EVERY = 0.8
    TAIL = 0.65

    def make_note(self):
        fall = synthio.LFO(waveform=RAMP_UP, rate=1 / 0.6, scale=-0.5, once=True)
        return synthio.Note(
            frequency=random.uniform(650, 760),
            waveform=SAW,
            # a fast on-off gargle, its pitch shaking as it falls
            amplitude=synthio.LFO(waveform=CROAK, rate=19, scale=CHIME_LEVEL),
            bend=synthio.LFO(rate=19, scale=0.12, offset=fall),
            envelope=synthio.Envelope(
                attack_time=0.01, decay_time=0.6, sustain_level=0.3, release_time=0.08
            ),
        )


class Geese(Repeats):
    """Canada geese flying south: a few nasal honks"""

    COUNT = 5
    EVERY = 0.3
    TAIL = 0.25

    def make_note(self):
        return synthio.Note(
            frequency=random.uniform(420, 540),
            waveform=SAW,
            amplitude=CHIME_LEVEL * random.uniform(0.6, 1.0),  # near & far birds
            bend=synthio.LFO(waveform=RAMP_UP, rate=1 / 0.1, scale=0.3, once=True),
            envelope=synthio.Envelope(
                attack_time=0.01, decay_time=0.18, sustain_level=0, release_time=0.05
            ),
        )


class Patter:
    """Rain on the mailbox: drops plinking at random over a soft hiss"""

    LENGTH = 3.0  # seconds
    DROPS = 30

    def __init__(self, synth):
        self.synth = synth
        self.hiss = synthio.Note(
            frequency=1800,  # the noise wave played fast: a hiss
            waveform=NOISE,
            amplitude=CHIME_LEVEL * 0.12,
            envelope=synthio.Envelope(
                attack_time=0.8, decay_time=0.1, sustain_level=1, release_time=0.8
            ),
        )
        self.times = []
        self.drop = None
        self.start = None

    def play(self):
        self.start = time.monotonic()
        self.times = sorted(random.uniform(0, self.LENGTH) for _ in range(self.DROPS))
        self.synth.press(self.hiss)

    def update(self):
        """Returns False once finished"""
        elapsed = time.monotonic() - self.start
        if elapsed >= self.LENGTH:
            self.synth.release((self.hiss, self.drop) if self.drop else self.hiss)
            return False
        if self.times and elapsed >= self.times[0]:
            self.times.pop(0)
            if self.drop:
                self.synth.release(self.drop)
            self.drop = synthio.Note(
                frequency=random.uniform(1400, 3800),
                waveform=SINE,
                amplitude=CHIME_LEVEL * random.uniform(0.2, 0.6),
                bend=synthio.LFO(waveform=RAMP_UP, rate=1 / 0.03, scale=0.4, once=True),
                envelope=synthio.Envelope(
                    attack_time=0.001, decay_time=0.04, sustain_level=0, release_time=0.02
                ),
            )
            self.synth.press(self.drop)
        return True


class Wind(Glide):
    """Wind gusting past the mailbox: a breathy whistle that rises and falls"""

    WAVE = HOLLOW
    PATH = ((0, 480), (1.1, 820), (1.9, 600), (2.8, 940), (3.8, 500))
    WOBBLE = (0.8, 0.05)
    ENVELOPE = (0.9, 1.0)


class Thunder:
    """Thunder: a crack, then a long uneven rumble.

    Comes a moment after the lightning (the theme's LIGHTNING flashes as the
    chime starts), as if the storm were a few miles off. The transducer is
    weak below ~300 Hz, so the rumble is noise rather than a low tone.
    """

    LENGTH = 3.6  # seconds, from the flash

    def __init__(self, synth):
        self.synth = synth
        self.crack = synthio.Note(
            frequency=160,
            waveform=NOISE,
            amplitude=CHIME_LEVEL,
            envelope=synthio.Envelope(
                attack_time=0.005, decay_time=0.35, sustain_level=0, release_time=0.1
            ),
        )
        rumble = synthio.Envelope(
            attack_time=0.2, decay_time=2.6, sustain_level=0, release_time=0.3
        )
        self.rumbles = [
            synthio.Note(
                frequency=hz,
                waveform=NOISE,
                envelope=rumble,
                amplitude=synthio.LFO(
                    waveform=RUMBLE, rate=rate, scale=CHIME_LEVEL * 0.55
                ),
            )
            for hz, rate in ((43, 2.3), (61, 3.1))
        ]
        self.delay = 0
        self.start = None
        self.cracked = self.rumbling = False

    def play(self):
        self.start = time.monotonic()
        self.delay = random.uniform(0.2, 0.8)  # flash first, then the sound
        self.cracked = self.rumbling = False

    def update(self):
        """Returns False once finished"""
        elapsed = time.monotonic() - self.start - self.delay
        if elapsed >= self.LENGTH:
            self.synth.release([self.crack] + self.rumbles)
            return False
        if elapsed >= 0 and not self.cracked:
            self.synth.press(self.crack)
            self.cracked = True
        if elapsed >= 0.15 and not self.rumbling:
            self.synth.press(self.rumbles)
            self.rumbling = True
        return True


# Winter: solstice, the long nights & the returning light


def jingle_tables(count, seed):
    """A few 64-sample noise waveforms: a buzzy, metallic "chik" when played as a note.
    A fixed little generator, so random.seed() elsewhere doesn't change them."""
    tables = []
    for _ in range(count):
        values = []
        for _ in range(64):
            seed = (seed * 1103515245 + 12345) & 0x7FFFFFFF
            values.append((seed >> 8) % 60001 - 30000)
        tables.append(array.array("h", values))
    return tables


JINGLES = jingle_tables(4, 1225)


class SleighBells(Repeats):
    """Sleigh bells going by: short bursts of metallic noise, accented on each beat
    (pure high tones sounded like a screechy bird on the mailbox, 2026-12-04)"""

    COUNT = 14
    EVERY = 0.09
    TAIL = 0.2

    def make_note(self):
        accent = 1.0 if self.played % 4 == 0 else random.uniform(0.45, 0.7)
        return synthio.Note(
            frequency=random.uniform(380, 620),
            waveform=random.choice(JINGLES),
            amplitude=CHIME_LEVEL * accent,
            envelope=synthio.Envelope(
                attack_time=0.001, decay_time=0.07, sustain_level=0, release_time=0.03
            ),
        )


class SleighRide(SleighBells):
    """Sleigh bells jingling for 3 seconds: the door sound when it moves"""

    COUNT = 33  # 33 shakes 0.09 s apart, then the tail: ~3 s


class Cuckoo:
    """A cuckoo clock: "cuck-oo, cuck-oo", two soft wooden-pipe notes falling a third"""

    # (start s, Hz, length s): G5 then E flat 5, twice
    CALLS = ((0.0, 784, 0.2), (0.25, 622, 0.32), (0.85, 784, 0.2), (1.1, 622, 0.32))
    LENGTH = 1.7

    def __init__(self, synth):
        self.synth = synth
        envelope = synthio.Envelope(
            attack_time=0.02, decay_time=0.15, sustain_level=0.7, release_time=0.08
        )
        self.notes = [
            synthio.Note(
                frequency=hz, waveform=HOLLOW, envelope=envelope, amplitude=CHIME_LEVEL
            )
            for _, hz, _ in self.CALLS
        ]
        self.start = None

    def play(self):
        self.start = time.monotonic()
        self.update()

    def update(self):
        """Returns False once finished"""
        elapsed = time.monotonic() - self.start
        if elapsed >= self.LENGTH:
            self.synth.release(self.notes)
            return False
        for note, (start, _, length) in zip(self.notes, self.CALLS):
            if start <= elapsed < start + length:
                if note not in self.synth.pressed:
                    self.synth.press(note)
            elif elapsed >= start + length and note in self.synth.pressed:
                self.synth.release(note)
        return True


class Handbells(Repeats):
    """A peal of eight handbells rung down the scale ("rounds"), ringing on"""

    PEAL = (1047, 988, 880, 784, 698, 659, 587, 523)  # C6 down to C5
    COUNT = len(PEAL)
    EVERY = 0.3
    TAIL = 1.4

    def make_note(self):
        # a long release, so each bell rings on under the next
        return synthio.Note(
            frequency=self.PEAL[self.played],
            waveform=BELL,
            amplitude=CHIME_LEVEL * 0.8,
            envelope=synthio.Envelope(
                attack_time=0.003, decay_time=1.6, sustain_level=0, release_time=1.0
            ),
        )


class Amen(Organ):
    """Church organ "Amen": the plagal cadence, F major to C major"""

    SCORE = (
        (698, 0, 1.2),  # F major: F5,
        (880, 0, 1.2),  # A5,
        (1047, 0, 1.2),  # C6
        (659, 1.25, 1.75),  # C major: E5,
        (784, 1.25, 1.75),  # G5,
        (1047, 1.25, 1.75),  # C6
    )
    LENGTH = 3.0


class Recording:
    """A recorded chime: a WAV file played on mixer voice 3"""

    def __init__(self, voice, path):
        self.voice = voice
        self.path = path
        self.file = None

    def play(self):
        self.file = open(self.path, "rb")
        self.voice.level = RECORDING_LEVEL
        self.voice.play(audiocore.WaveFile(self.file))

    def update(self):
        """Returns False once finished"""
        if self.voice.playing:
            return True
        self.file.close()
        return False


# Chime names for the themes' CHIMES
CHIMES = {
    "doorbell": Doorbell,
    "boing": Boing,
    "laser": Laser,
    "frog": Frog,
    "saucer": Saucer,
    "ghost": Ghost,
    "howl": Howl,
    "bats": Bats,
    "organ": Organ,
    "gobble": Gobble,
    "geese": Geese,
    "patter": Patter,
    "wind": Wind,
    "thunder": Thunder,
    "sleigh bells": SleighBells,
    "sleigh ride": SleighRide,
    "cuckoo": Cuckoo,
    "handbells": Handbells,
    "amen": Amen,
}


def make_chimes(synth, voice):
    """The theme's chimes; WAV files missing from sounds/ are left out"""
    chimes = []
    for name in theme_settings.CHIMES:
        if not name.endswith(".wav"):
            chime = CHIMES[name](synth)
            chime.name = name  # e.g. so only the thunder flashes the lights
            chimes.append(chime)
            continue
        try:
            open(sound_dir + name, "rb").close()
        except OSError:
            if verbose:
                print("No", sound_dir + name, "- chime left out")
            continue
        chime = Recording(voice, sound_dir + name)
        chime.name = name
        chimes.append(chime)
    return chimes


class DoorCreak:
    """Plays on mixer voice 1 (recorded chimes on voice 3), over the song on voice 0

    on_chime, if given, is called with the chime's name as each chime starts
    (e.g. to flash the lights).
    """

    def __init__(self, mixer, on_chime=None):
        self.voice = mixer.voice[1]
        self.voice.level = volume
        self.synth = synthio.Synthesizer(
            channel_count=MIXER_CHANNELS, sample_rate=MIXER_SAMPLE_RATE
        )
        self.voice.play(self.synth)

        name = theme_settings.DOOR_SOUND
        self.door_sound = CHIMES[name](self.synth) if name else None
        if self.door_sound:
            self.door_sound.name = name
        self.door_armed = True  # False after the jingle, until the door is still

        self.chimes = make_chimes(self.synth, mixer.voice[3])
        self.on_chime = on_chime
        self.chime = None  # the chime now playing
        self.still_since = time.monotonic()
        self.chime_gap = random.uniform(*CHIME_GAP)

        self.gravity = None  # smoothed gravity direction
        self.last_gravity = None
        self.last_time = 0

    @property
    def playing(self):
        return self.chime is not None

    def update(self, x, y, z):
        """Call often with the accelerometer reading (in G)"""
        now = time.monotonic()
        if self.chime and not self.chime.update():
            self.chime = None
        if self.gravity is None:
            self.gravity = [x, y, z]
            self.last_gravity = list(self.gravity)
            self.last_time = now
            return
        g = self.gravity
        for i, value in enumerate((x, y, z)):
            g[i] += SMOOTHING * (value - g[i])

        elapsed = now - self.last_time
        if elapsed < MEASURE_EVERY:
            return
        speed = math.degrees(angle_between(self.last_gravity, g)) / elapsed
        self.last_gravity = list(g)
        self.last_time = now

        if speed < QUIET_SPEED:
            if self.chime is None:
                self.door_armed = True  # still & quiet: the next swing jingles
            if (
                self.chimes
                and self.chime is None
                and now - self.still_since > self.chime_gap
            ):
                self.chime = random.choice(self.chimes)
                self.chime.play()
                if self.on_chime:
                    self.on_chime(self.chime.name)
                self.still_since = now
                self.chime_gap = random.uniform(*CHIME_GAP)
            return
        self.still_since = now
        if (
            self.door_sound
            and self.door_armed
            and self.chime is None
            and speed > MOVE_SPEED
        ):
            self.door_armed = False
            self.chime = self.door_sound
            self.chime.play()
            if verbose:
                print("Door moving ({:.0f} deg/s): {}".format(speed, self.chime.name))


def angle_between(a, b):
    """Angle in radians between two 3D vectors"""
    dot = a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
    lengths = math.sqrt(
        (a[0] ** 2 + a[1] ** 2 + a[2] ** 2) * (b[0] ** 2 + b[1] ** 2 + b[2] ** 2)
    )
    if lengths == 0:
        return 0
    return math.acos(min(max(dot / lengths, -1), 1))
