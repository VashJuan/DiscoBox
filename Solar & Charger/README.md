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
