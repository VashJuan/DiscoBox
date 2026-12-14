# SPDX-FileCopyrightText: 2023 John Cornelison for Vashon Software
# SPDX-License-Identifier: MIT

"""Disco Mailbox - Using RP2040 Prop-Maker Feather"""
# https://www.adafruit.com/product/5768
# https://learn.adafruit.com/adafruit-rp2040-prop-maker-feather

# Modules in this folder:
#   config.py      settings (production, verbose, theme, sound files, effects on/off)
#   themes/        one file per seasonal theme (lights, door sound, chimes)
#   sensors.py     VL53L1X distance sensor & LIS3DH accelerometer
#   lights.py      onboard status LED, NeoPixel animations & music pulse
#   prop_servo.py  servo sweep
#   sound.py       I2S audio, mixer & start-up audio tests
#   creak.py       door jingle & chimes (when door_creak is True)
#   whistle.py     slide whistle from the distance sensor (when slide_whistle is True)
# The experimental arpeggiator lives apart, in arpy_mode/.

import gc
import time

import board
import busio
from digitalio import DigitalInOut

from config import (
    verbose,
    production,
    mp3files,
    door_creak,
    slide_whistle,
    music_lights,
    distance_sensor,
    accelerometer,
    slow_tick_ms,
    lights_fade_in,
    servo_delay,
    i2c_khz,
    theme,
    theme_settings,
)
import sound


def timing(label):
    """Seconds since power-up (time.monotonic() starts at boot), and free memory"""
    print("{:.2f} s: {} ({} KB free)".format(time.monotonic(), label, gc.mem_free() // 1024))


timing("main.py started, theme " + theme)

#################################################
# Power test (boot_only in config.py): leave the external power off and blink
# the Feather's own status LED, which runs from the board's 3.3 V
import config  # pylint: disable=wrong-import-position

if getattr(config, "boot_only", False):
    import neopixel

    status = neopixel.NeoPixel(board.NEOPIXEL, 1, brightness=0.1)
    print("boot_only: amp, NeoPixels & servo unpowered; blinking the status LED")
    while True:
        status[0] = (0, 60, 0)
        time.sleep(0.5)
        status[0] = 0
        time.sleep(0.5)

#################################################
# provide power to the external components (speaker amp, NeoPixels, servo)
external_power = DigitalInOut(board.EXTERNAL_POWER)
external_power.switch_to_output(value=True)

#################################################
# Music first: start a song before loading the (slow) animation libraries
audio, mixer = sound.setup_audio(test_clips=not production)
if not production:
    sound.play_test_sounds(audio, mixer)

song_index = sound.first_song_index()
song_decoder = sound.open_song_decoder()
song = sound.play_song(audio, mixer, song_decoder, mp3files[song_index])
sound.remember_next_song(song_index)
timing("first song started")

import sensors  # pylint: disable=wrong-import-position
import lights  # pylint: disable=wrong-import-position
from prop_servo import ServoSweep  # pylint: disable=wrong-import-position

timing("libraries imported")

#################################################
# Set up the hardware
# The show goes on if a sensor is missing or drops out: the servo, NeoPixels
# & speaker are outputs that never fail when unplugged, but the I2C sensors raise
# One bus for the STEMMA QT connector & the onboard accelerometer, slowed to
# i2c_khz so a long cable to the distance sensor still works
i2c = busio.I2C(board.SCL, board.SDA, frequency=i2c_khz * 1000)
TOF_RETRY = 5  # seconds between tries to find a missing distance sensor
tof_tried = 0


def connect_tof():
    """The distance sensor, or None if it isn't plugged in (tried every TOF_RETRY s)"""
    global tof_tried
    tof_tried = time.monotonic()
    try:
        return sensors.setup_tof(i2c)
    except (ValueError, OSError, RuntimeError) as error:
        if verbose:
            print("No distance sensor:", error)
        return None


vl53 = None
if distance_sensor:
    vl53 = connect_tof()
    if vl53 is None:
        print("No distance sensor: the show goes on without the whistle")
else:
    print("Distance sensor switched off in config.py")
# The panel fades in from dark, then the servo starts once it's fully up
# (lights_fade_in & servo_delay in config.py; longer for a weak power supply)
animations, pixels = lights.setup_animations()
prop_servo = ServoSweep(start_at=time.monotonic() + lights_fade_in + servo_delay)
lis3dh = None
if accelerometer:
    try:
        lis3dh = sensors.setup_accelerometer(i2c)
    except (ValueError, OSError, RuntimeError) as error:
        print("No accelerometer: the show goes on without the door sounds:", error)
else:
    print("Accelerometer switched off in config.py")
timing("sensors, servo & lights set up")

lightning = lights.Lightning(pixels) if theme_settings.LIGHTNING else None

creak = None
if door_creak and accelerometer:  # creak & chimes need the accelerometer
    from creak import DoorCreak

    creak = DoorCreak(mixer, on_chime=lightning.start if lightning else None)

whistle = None
if slide_whistle and distance_sensor:  # whistle & beam sounds need the distance sensor
    from whistle import SlideWhistle, BeamSounds

    # a theme's BEAM_SOUNDS (e.g. Halloween's scream & cry) replace the whistle
    whistle = BeamSounds(mixer) if theme_settings.BEAM_SOUNDS else SlideWhistle(mixer)

ducker = sound.SongDucker(mixer)
timing("door & beam sounds set up")

pulse = lights.MusicPulse(pixels, song_decoder) if music_lights else None

# ################################################
loop_inner = 0
lights_fading = not music_lights  # MusicPulse fades itself in


def tick():
    """One pass of sensors, lights & servo; runs while a song plays"""
    global loop_inner, vl53, lights_fading
    loop_inner += 1
    if verbose and (not loop_inner % 100):
        print("Inner Loop count: ", loop_inner)

    # -----------------
    # region Measure distance
    if distance_sensor and vl53 is None and time.monotonic() - tof_tried > TOF_RETRY:
        vl53 = connect_tof()
        if vl53:
            print("Distance sensor found")
    try:
        if vl53 and vl53.data_ready:
            distance = vl53.distance  # cm, or None when nothing is in range
            vl53.clear_interrupt()
            if verbose and not loop_inner % 25:
                print("Distance: {} cm".format(distance))
            if whistle:
                whistle.distance(distance)
    except (OSError, RuntimeError) as error:  # unplugged mid-show
        print("Distance sensor lost:", error)
        vl53 = None
        if whistle:
            whistle.distance(None)
    if whistle:
        whistle.update()
    # endregion

    # -----------------
    # region Read LIS3DH values
    if lis3dh:
        try:
            x, y, z = sensors.read_acceleration(lis3dh)
            if verbose and lis3dh.tapped:
                print("Tapped!")
        except (OSError, RuntimeError) as error:
            print("Accelerometer read failed:", error)
        else:
            # lis3dh.shake() averages readings over a 0.1 s sleep, which stalled the
            # animations; check the reading we already have instead (12 m/s^2 ~ 1.22 G)
            if verbose and (x * x + y * y + z * z) > 1.22**2:
                print("Shaken!")
            if creak:
                creak.update(x, y, z)
    # endregion

    # Turn the song down while an effect plays
    ducker.update(
        (creak is not None and creak.playing)
        or (whistle is not None and whistle.playing)
    )

    # -----------------
    # Next step of the external neopixel animation
    # How to make responsive animations???
    # https://docs.circuitpython.org/projects/led-animation/en/latest/api.html#adafruit_led_animation.animation.Animation
    # https://learn.adafruit.com/cooperative-multitasking-in-circuitpython-with-asyncio?view=all
    # while lightning flashes, the animations & music pulse wait
    if lights_fading:
        lights_fading = lights.fade_in(pixels)
    flashing = lightning is not None and lightning.update()
    if not flashing:
        animations.animate()
    if pulse and not flashing:
        pulse.update()  # brightness follows the song's loudness
        if verbose and not loop_inner % 25:
            print("Loudness: {:.0f}  brightness: {:.3f}".format(
                song_decoder.rms_level, pixels.brightness))

    # -----------------
    prop_servo.step()


slow_ticks = 0
while True:
    # This allows you to do other things while the audio plays!
    while song.playing:
        started = time.monotonic_ns()
        tick()
        took = (time.monotonic_ns() - started) // 1_000_000
        if took > slow_tick_ms:
            slow_ticks += 1
            print("Slow tick #{}: {} ms".format(slow_ticks, took))
    song_index = (song_index + 1) % len(mp3files)
    song = sound.play_song(audio, mixer, song_decoder, mp3files[song_index])
    sound.remember_next_song(song_index)
