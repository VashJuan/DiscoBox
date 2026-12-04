# SPDX-FileCopyrightText: 2026 John Cornelison for Vashon Software
# SPDX-License-Identifier: MIT

"""Winter holidays theme: the solstice, the long nights & the returning light.

Songs are classical, early music & solstice pieces (carols on organ and
strings, Bach, chant, Celtic midwinter), not commercial Christmas songs (John).
"""

# Lights: animation names from lights.py, shown in random order
SHOW = (
    "snowfall",
    "aurora",
    "returning sun",
    "star sparkle",
    "candle flicker",  # solstice candles
    "ice sparkle",
    "evergreen pulse",
    "holly comet rows",
)
LIGHTNING = False  # no flashes

# Door sound (creak.py) when the door moves: a name from creak.CHIMES, or None
DOOR_SOUND = "cuckoo"  # a cuckoo clock (the sleigh-bell jingle was just noise over the music)

# Chimes while the door is still: names from creak.CHIMES,
# or a 22050 Hz mono 16-bit WAV file in sounds/ (skipped if not on the board).
# Sleigh bells twice, so they come round more often
CHIMES = ("sleigh bells", "handbells", "amen", "wind", "sleigh bells")

# Slide whistle (whistle.py): a little wobble, like a winter wind in the slot
WHISTLE_VIBRATO = 0.03
# WAVs in sounds/ to play instead of the whistle (whistle.BeamSounds); () = the whistle
# Santa (Windows TTS, deepened; made 2026-12-04) instead of the whistle
# and carolers' handbells (tools/make_handbells.py)
BEAM_SOUNDS = ("hohoho.wav", "merry.wav", "dasher.wav", "rudolph.wav", "handbells.wav")
