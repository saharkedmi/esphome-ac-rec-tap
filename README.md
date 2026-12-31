# ESPHome AC control without a connector: tapping the REC line

> [!WARNING]
> **This is the old prototype. The current project is
> [ac-rec-tap-board](https://github.com/saharkedmi/ac-rec-tap-board)**: a finished single board, with its firmware,
> installation guide and the `electra_ac` component. New work happens only there. This repository stays online for
> reference, and so that existing configs that load the component from here keep working.
>
> **זה האבטיפוס הישן. הפרויקט המעודכן: [ac-rec-tap-board](https://github.com/saharkedmi/ac-rec-tap-board).**

**Make an IR-controlled split AC smart when it has no Wi-Fi, UART or "smart kit" connector.** An
ESP32 is wired onto the indoor unit's **demodulated IR receiver line (REC)**. It **reads every press of
the original remote** and **injects complete commands** on the same wire. There is no IR LED, no line of
sight and no visible hardware, and Home Assistant stays in sync in both directions.

![wiring](docs/img/wiring.svg)

> [!IMPORTANT]
> This is for ACs that **have no dedicated connector** for a Wi-Fi module (no CN-WIFI / UART / "smart
> kit" header), and for which no ready-made local integration exists. If your unit *has* such a port,
> a UART-based solution (Midea, Gree, Haier, AUX …) is a better choice.

## How it works

```mermaid
flowchart LR
    R[Original remote] -- IR 38 kHz --> RX[IR receiver<br/>in the indoor unit]
    RX -- "REC: demodulated,<br/>active-low" --> MCU[AC display MCU]
    RX -. same wire .-> D1[Schottky + 10k] --> G4[ESP32 GPIO4<br/>remote_receiver]
    G5[ESP32 GPIO5<br/>remote_transmitter<br/>no carrier] --> Q1[2N7000<br/>open-drain] -. pulls REC low .-> MCU
    G4 <--> HA[(Home Assistant<br/>climate entity)]
    G5 <--> HA
```

- **Listen:** the IR receiver turns light into a clean baseband signal on REC. A Schottky diode and a
  pull-up let the ESP read it **without loading the line**, which a resistor divider does (see why in [hardware.md](docs/hardware.md#receive-path-why-a-diode-and-not-a-divider)).
- **Talk:** a 2N7000 pulls REC low with the protocol's exact timing, exactly like the receiver does.
  ESPHome's `remote_transmitter` runs with `carrier_duty_percent: 100%`, giving baseband pulses with no 38 kHz.
- **Understand:** a small ESPHome `climate_ir` component (`electra_ac`) encodes and decodes the
  **Electra / YKR 104-bit** protocol (Electra, Tadiran, Tornado and many Chinese OEM boards). Remote presses update HA.
  HA commands go out as full frames.

## What you get

- A standard Home Assistant `climate` entity: off / heat / cool (+ dry, fan, auto), **16–30 °C in 0.5 °C
  steps**, fan auto / low / medium / high, and room temperature from any HA sensor.
- **Two-way sync:** use the remote as usual, and HA follows within ~1 s.
- The AC behaves exactly as before. If the ESP dies, idles or loses Wi-Fi, the line is untouched.
- 7 cheap parts, no mains wiring, fully reversible.

## Repository

| Path | What |
|---|---|
| [`docs/build-guide.md`](docs/build-guide.md) | **Start here.** Every step from opening the unit to HA, with the checks in between |
| [`docs/hardware.md`](docs/hardware.md) | Schematic, BOM, why each part is there, power and boot pitfalls, Wi-Fi, safety |
| [`hardware/`](hardware) | **Plug-in PCB** for the ESP32-C3 SuperMini: KiCad project, Gerbers, BOM, 3D STEP model |
| [`docs/protocol.md`](docs/protocol.md) | Timing, byte map, **captured real frames**, how the fields were decoded |
| [`docs/troubleshooting.md`](docs/troubleshooting.md) | Every failure from the first build, with its cause and fix |
| [`esphome/ac-sniffer.yaml`](esphome/ac-sniffer.yaml) | Step 1 firmware: record the remote, with a live REC-line debug sensor |
| [`esphome/ac-controller.yaml`](esphome/ac-controller.yaml) | Step 2 firmware: full two-way climate entity |
| [`esphome/components/electra_ac`](esphome/components/electra_ac) | The ESPHome external component (C++) |
| [`tools/electra_frame.py`](tools/electra_frame.py) | Decode raw logs and hex frames, build frames and `transmit_raw` timings |
| [`homeassistant/examples.yaml`](homeassistant/examples.yaml) | Thermostat card and example automations |

## Optional: the carrier PCB

Instead of hand-wiring the tap, you can order a 19 × 34 mm carrier that the SuperMini plugs into. It holds the RX/TX
parts, a power-good soft start that replaces the EN capacitor the SuperMini can't take, a bulk
capacitor, ESD protection and a JST connector to the AC. See [`hardware/`](hardware/README.md).
It is designed and checked in KiCad (ERC/DRC clean) but **not built yet**.

<p align="center"><img src="hardware/docs/img/hw/pcb-iso-bare.png" width="45%" alt="REC-tap carrier PCB"> <img src="hardware/docs/img/hw/pcb-iso.png" width="45%" alt="With the SuperMini plugged in"></p>

## Quick start

```bash
pip install esphome
cp esphome/secrets.example.yaml esphome/secrets.yaml   # fill in Wi-Fi

# 1. bench: flash the sniffer over USB
esphome run esphome/ac-sniffer.yaml

# 2. install in the AC (USB disconnected!), press remote buttons, save the log
esphome logs esphome/ac-sniffer.yaml > presses.log
python tools/electra_frame.py raw presses.log

# 3. OTA the controller
esphome run esphome/ac-controller.yaml --device <ip>
```

You can also use the component straight from GitHub:

```yaml
external_components:
  - source:
      type: git
      url: https://github.com/saharkedmi/esphome-ac-rec-tap
      ref: main
      path: esphome/components
    components: [electra_ac]
```

## The three things that go wrong

1. **Wrong pad.** On an unpopulated 3-pad receiver footprint, the middle pad is usually **GND**. Measure first.
2. **Resistor divider on REC.** The receiver's pull-up is weak (20–50 kΩ). A 3 kΩ divider pulls the line
   to ~0.5V, and both the ESP and the AC go deaf. Use the diode.
3. **Power after the receiver's filter resistor.** A 100 Ω RC filter feeds the receiver. Take 5V from the
   connector side, add 220–470 µF at the ESP and **10 µF on EN** for a clean boot.

## Tested on

| | |
|---|---|
| AC | ~7–8 year old wall split, Changzhou OEM display PCB `SX-FA1-D-V3` / `SW-F81-D-03`, Electra-family remote |
| MCU | ESP32-C3 SuperMini (Arduino framework) |
| ESPHome | 2026.6 |
| Home Assistant | 2026.6 |

Verified on this unit: HA → AC (turn on, heat/cool, setpoint, off) and remote → HA sync; setpoints 20.5–24 °C and all four fan speeds decoded from the remote.
Not yet verified: dry, fan-only and auto modes, whose values come from the protocol family, and swing.

## Safety

Unplug the AC from the wall before opening it. Never connect USB to the ESP while it is powered from
the AC. Everything here is on the low-voltage display board, so stay there. This modifies your appliance and
may void its warranty. See [hardware.md → Safety](docs/hardware.md#safety).

## License

[MIT](LICENSE)
