# SPDX-FileCopyrightText: 2023 John Cornelison for Vashon Software
# SPDX-License-Identifier: MIT

"""Servo motor on the Prop-Maker's servo header"""

import time

import board
import pwmio
from adafruit_motor import servo


class ServoSweep:
    """Move the servo back and forth, 5 degrees per step"""

    step_interval = 0.07  # seconds per 5 degree step: ~2.5 s per sweep (at 0.2 it didn't move; cause unknown)

    def __init__(self, start_at=0):
        """start_at: time.monotonic() before which the servo stays still"""
        # duty_cycle 0 sends no pulses, so the servo stays limp (no current)
        # until the first step; 2**15 was a 10 ms pulse that jolted it at power-up
        pwm = pwmio.PWMOut(board.EXTERNAL_SERVO, duty_cycle=0, frequency=50)
        self.servo = servo.Servo(pwm)
        self.angle = 0
        self.angle_plus = True
        self.last_step = 0
        self.start_at = start_at

    def step(self):
        now = time.monotonic()
        if now < self.start_at or now - self.last_step < self.step_interval:
            return
        self.last_step = now
        self.servo.angle = self.angle
        if self.angle_plus:
            self.angle += 5
        else:
            self.angle -= 5
        if self.angle == 180:
            self.angle_plus = False
        elif self.angle == 0:
            self.angle_plus = True
