# Solar charger board

Candidate power board for running DiscoBox from a Li-ion cell and a small solar panel. It isn't wired into DiscoBox yet.

**Part:** WatangTech 5V Solar Charge Controller (JEITA Li-ion charger, 5V/3.3V outputs, 18650)
**Bought from:** <https://www.amazon.com/dp/B0FQP915R9>

The product page saved locally in this folder is git-ignored.

## Specs (from the listing)

- **Battery:** one 3.7 V Li-ion cell (e.g. 18650), with or without an NTC thermistor; JEITA temperature-controlled charging when an NTC is used
- **Charge input:** 5 V solar panel (4.5–6 V) or USB-C; USB takes priority when both are present; up to 950 mA charge current
- **Outputs:** regulated 5 V at 1 A and 3.3 V at 1.5 A, on pin headers and a USB-A port
- **Control and status pins** (headers not soldered): `CHRG`, `DONE`, `VBAT`, `5V EN`, `3V3 EN`
- **Protection:** overcharge, over-discharge, overcurrent and reverse polarity, with an LED alarm for bad connections
- **Indicators:** on-board LEDs for charge/discharge state and battery voltage

## Notes for DiscoBox

- The 5 V output (1 A) could power the board through USB or 5V/VIN; check the total current of the servo, amp and LEDs against that 1 A limit first.
- `CHRG` and `DONE` could go to spare GPIOs to report charge status. `VBAT` could go to an analog pin through a voltage divider to read the battery level.
- `5V EN` could let the code switch power off to save the battery.

## Bench test, 2026-12-04: not enough power on battery alone

- Battery: two EBL 18650 cells **in parallel**, 4.2 V (fully charged). Correct for this board.
- With the battery only, the show doesn't run properly. With USB-C into the board's charge
  input as well (from a wall supply or a USB power bank), it works.
- Why: with USB-C present, the 5 V output comes straight from the USB input. On battery alone,
  the board's boost converter must raise 3.7 V to 5 V, and it's rated only 1 A. Every door
  opening is a cold start: the amp, 64 NeoPixels (now up to 0.75 brightness outdoors) and the
  servo all start within about a second. Their surge probably dips the 5 V and resets the Feather.
- Still to test: (1) start on USB-C, then unplug it: does it keep running? (2) on battery,
  unplug the servo; (3) on battery, `outdoor_lights = False` in `config.py`.

## 2026-12-05: caps added, start-up staggered; still dead on battery

- 1000 µF across the board's 5 V output (before the door switch) and another at the
  Prop-Maker's power input. Still nothing happens on battery alone; it works with the USB pack.
- The code now staggers start-up: amp with the first song, the panel fades in from dark over
  `lights_fade_in` (2 s), the servo starts `servo_delay` (1 s) after that and gets no pulses
  until then (it used to get a 10 ms pulse at power-up).
- "Nothing happens" means the Feather doesn't boot at all. Before `main.py` runs, the external
  power rail is off and the Feather draws only ~30 mA, so this isn't the loads' surge. Next:
  with a meter, battery only, nothing connected: is there 5 V on the output? If not, check
  whether `5V EN` must be pulled high, whether the board wants a button press or a charger to
  wake its protection after a trip, and the cell voltage at the board.
- **Found (2026-12-05):** board alone on battery: 5.06 V out, but ~0 V with the 1000 µF cap
  across the output. The empty cap trips the boost converter's short-circuit protection.
  The cap at the Prop-Maker does the same each time the door switch closes. **Fix: remove both
  caps** (wake the board with USB-C or by reconnecting the battery if it stays off), then
  retest the show on battery. If a reservoir is still needed: ~100 µF, or 1000 µF charged
  through ~10 Ω with a Schottky across the resistor (anode at the cap) so it can still
  discharge fast.
- **Caps out, 2026-12-05:** with `boot_only = True` the Feather blinks on 5 V mains into the
  board, but stops on battery alone. The cells were down to **3.0 V** (4.2 V on 12-04), at the
  board's over-discharge cutoff, so it can't hold 5 V under load. Recharging. Next: after
  charging, check how fast the cells drop with nothing connected (worn cells?), measure the
  board's standby current from the battery, then retest `boot_only` and the show on battery.
- **New panel, 2026-12-07:** the old panel stopped working (probably the epoxy sealant put on it).
  When the new panel was hooked up, something smelled of magic smoke, source not found. The
  Prop-Maker was fine: its blinking green LED was just `boot_only` still set on the board. With
  `boot_only = False` (winter theme) the show runs again. Keep an eye on the charger board and
  check that the new panel's voltage is within the charger's solar-input rating.
