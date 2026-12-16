# Build guide, step by step

This guide follows the order things were actually done, including the checks between steps.
Plan on two evenings: one for the hardware and protocol, and one for the integration.

- [0. Tools and prerequisites](#0-tools-and-prerequisites)
- [1. Open the unit and identify the nets](#1-open-the-unit-and-identify-the-nets)
- [2. Build the interface](#2-build-the-interface)
- [3. Flash the sniffer on the bench](#3-flash-the-sniffer-on-the-bench)
- [4. Install and verify the receive path](#4-install-and-verify-the-receive-path)
- [5. Record the remote and decode the protocol](#5-record-the-remote-and-decode-the-protocol)
- [6. Inject a first command](#6-inject-a-first-command)
- [7. Flash the full controller (OTA)](#7-flash-the-full-controller-ota)
- [8. Verify both directions](#8-verify-both-directions)
- [9. Home Assistant](#9-home-assistant)
- [Adapting to a different AC](#adapting-to-a-different-ac)

## 0. Tools and prerequisites

- A multimeter with a resistance range. An oscilloscope or logic analyser is nice to have but not needed:
  the ESP itself is the logic analyser here.
- A fine-tip soldering iron, thin wire (AWG 28–30), heat-shrink tubing.
- **ESPHome**, either the Home Assistant add-on/Device Builder or `pip install esphome`.
- A USB cable for the first flash only.

## 1. Open the unit and identify the nets

1. **Unplug the AC from the wall.** Wait a few minutes.
2. Remove the front cover and find the **display/receiver PCB**. It's the one behind the LED window, with
   the IR receiver (3-pin, black, domed) either on it or on a small daughter board wired to it.
3. Find the connector that brings power and the receiver signal to it. On this unit it was **CN1**:
   orange = +5V, brown = GND, yellow = REC.
4. Confirm with the Ω range, as described in [hardware.md → Find the right pad](hardware.md#find-the-right-pad-before-you-solder):
   - which pad/wire is **GND**,
   - which is **REC** (receiver OUT → MCU input),
   - where the **5V** comes in, and whether there is a **series resistor** (filter) between the connector and
     the receiver's supply. You need to take power *upstream* of it.
5. Take a clear photo of the board before soldering anything.

> Pitfall #1: an unpopulated 3-pad receiver footprint (REC1 here) is tempting. Its middle pad
> is GND. Measure it, and don't assume.

## 2. Build the interface

Build it on a scrap of perfboard, or dead-bug style on the ESP's pins. See the [schematic](img/wiring.svg) and the
[BOM](hardware.md#bill-of-materials).

1. **D1** Schottky, **cathode (band) to REC**, anode to GPIO4.
2. **R1** 10 kΩ from GPIO4 to 3V3.
3. **Q1** 2N7000: drain to REC, source to GND, gate via **R2** (100 Ω–1 kΩ) to GPIO5, **R3** 10 kΩ gate→GND.
4. **C1** 220–470 µF across the ESP's 5V and GND pins, observing polarity.
5. **C2** 10 µF from **EN** to GND.
6. Three wires to the AC: **5V** (from the connector side of the filter resistor), **GND**, **REC**.

Insulate everything. The board will sit in a warm, slightly humid box for years.

> Pitfall #2: do **not** use a resistor divider for the receive path. It loads the receiver's weak
> pull-up and the AC stops hearing its own remote. [Why](hardware.md#receive-path-why-a-diode-and-not-a-divider).

## 3. Flash the sniffer on the bench

1. Copy `esphome/secrets.example.yaml` to `secrets.yaml` and fill in your Wi-Fi.
2. Flash [`esphome/ac-sniffer.yaml`](../esphome/ac-sniffer.yaml) over USB:
   ```
   esphome run esphome/ac-sniffer.yaml
   ```
3. Check it joins Wi-Fi and appears in Home Assistant (Settings → Devices → ESPHome).
4. **Unplug USB.** From now on use the Wi-Fi logs (`esphome logs esphome/ac-sniffer.yaml`, or *Logs* in
   the Device Builder) and OTA. USB and the AC's 5V must never be connected together.

## 4. Install and verify the receive path

1. Connect the three wires to the AC and plug the AC back in.
2. Within ~20 s the ESP should be online in HA. If the blue LED blinks once and nothing happens, the
   rail is ramping too slowly. You forgot C2, or the supply sags ([Power](hardware.md#power-take-5v-before-the-filter-resistor)).
3. **First test: the AC must still obey its remote.** If it doesn't, something is loading REC. Disconnect
   GPIO4's path, then Q1's drain, to find which one.
4. Watch the **`REC line (debug)`** binary sensor in HA. It should be `off` when idle and flick `on` with every
   press of the remote. If it's stuck `on` (LOW), go back to step 1 of this guide: you are probably on the wrong pad.
5. Measure the idle levels in the [checklist](hardware.md#before-closing-the-unit).

## 5. Record the remote and decode the protocol

1. Open the ESP's log.
2. Press **one button at a time**, with 3–5 seconds between presses, and note what you pressed:
   temp up, temp down, fan ×N, each mode, power off, power on.
3. Each press produces a `Received Raw:` dump, and possibly some false matches (`LG`, `JVC`, `NEC`...)
   from decoders that only look at the first 32 bits. Ignore those.
4. Save the log to a file and decode everything at once:
   ```
   python tools/electra_frame.py raw my-presses.log
   ```
   For an Electra/YKR unit you'll see `C3 ...` frames with `valid True`. Compare consecutive frames
   to map each field, as described in [protocol.md](protocol.md#how-the-fields-were-found).
5. **Check the boundaries.** Record the lowest and highest setpoint, each fan speed and each mode your remote
   offers, so nothing in the encoder is a guess.

If your frames don't decode as Electra, you still have everything you need. The raw timings give
you the header/bit durations, and diffing frames per key is the same exercise. ESPHome's built-in
`climate_ir` platforms (`coolix`, `midea_ir`, `tcl112`, `daikin`, `fujitsu_general`, `gree`, …) all
accept `receiver_id` and work on REC as long as the transmitter has `carrier_duty_percent: 100%`.

## 6. Inject a first command

Before writing any climate code, prove that the MCU accepts injected frames. With the sniffer firmware
still running, replace its `output:` block (it holds GPIO5) with a transmitter and a test button that
replays one captured frame (here: heat 23 °C, auto, power key):

```yaml
remote_transmitter:
  id: ac_tx
  pin: GPIO5
  carrier_duty_percent: 100%

button:
  - platform: template
    name: "Inject test frame"
    on_press:
      - remote_transmitter.transmit_raw:
          transmitter_id: ac_tx
          carrier_frequency: 0Hz
          code: [ ... ]   # paste from: python tools/electra_frame.py encode --mode heat --temp 23 --fan auto --key power --timings
```

When you press it, you should hear the AC beep and see it turn on. Because the receiver input is the same
wire, the ESP also logs the frame it just sent. That's a free loop-back test of your timing.

## 7. Flash the full controller (OTA)

1. Copy [`esphome/components/electra_ac`](../esphome/components/electra_ac) next to your YAML. With the HA add-on, that's
   `/config/esphome/components/electra_ac`.
2. Use [`esphome/ac-controller.yaml`](../esphome/ac-controller.yaml) and set `room_sensor` to a temperature sensor
   in the room. The REC line is one-way, so the AC's own sensor isn't available.
3. Install over Wi-Fi:
   ```
   esphome run esphome/ac-controller.yaml --device <ip-or-name.local>
   ```
   The first build of the C3 toolchain takes several minutes.

## 8. Verify both directions

| Test | Expected |
|---|---|
| HA: turn on in heat | AC beeps and starts; log shows `Sending:` then the same frame as `Received:` |
| HA: setpoint ±0.5 | AC beeps, display changes |
| HA: fan modes | AC display/fan changes |
| HA: off | AC turns off |
| Remote: temp down ×2 | HA follows within ~1 s |
| Remote: off | HA shows *off* |
| Power-cycle the AC at the wall | ESP comes back on its own (C2) |

Our test run:

| Time | Frame from the remote | HA shows |
|---|---|---|
| 22:12:14 | 22.5 °C heat | heat 22.5 |
| 22:12:39 | 22 °C heat | heat 22 |
| 22:12:47 | off | off |

## 9. Home Assistant

You get a standard `climate.*` entity: modes off/heat/cool (+ dry/fan/auto), 16–30 °C in 0.5 °C
steps, fan auto/low/medium/high, current temperature from your room sensor. It works with the
thermostat card, voice assistants and automations like any other climate entity. See
[`homeassistant/examples.yaml`](../homeassistant/examples.yaml).

## Adapting to a different AC

| Your unit | What to change |
|---|---|
| Different remote family | Find the protocol with the sniffer and use an ESPHome `climate_ir` platform or adapt `electra_ac.cpp`. The hardware stays the same. |
| Receiver supply is 3.3V | Same circuit. D1 is no longer needed for level shifting, but keep it: it is what keeps the line unloaded. |
| REC idles LOW (rare) | Flip `inverted:` on both pins and drive Q1 the other way (use a P-FET or push-pull). Measure first. |
| No room for the ESP inside | Bring the 3 wires out to a small box. Keep REC short (< 30 cm) or use twisted pair with GND. |
| Classic ESP32 instead of C3 | `board: esp32dev`; drop `variant` and `hardware_uart: USB_SERIAL_JTAG`; move `status_led` to GPIO2. Keep GPIO4 for RX but move TX to **GPIO16**: on the classic ESP32, GPIO5 is a strapping pin that can toggle during boot, which would inject noise on REC. Also keep 0, 2, 12 and 15 away from the MOSFET gate. |
