# REC-tap carrier for the ESP32-C3 SuperMini

A 19 × 34.4 mm two-layer board that the ESP32-C3 SuperMini plugs into, the way a
balcony hangs off a building: all of the tap electronics sit **under** the module, between its two
pin rows, and a short "balcony" past the USB end carries the 3-pin connector to the air
conditioner and two M2 screw holes. It replaces the hand-wired protoboard from the
[build guide](../docs/build-guide.md) with one plug-in part, and it fixes the problems that
build has to work around by hand.

<p align="center">
  <img src="docs/img/hw/pcb-iso.png" width="48%" alt="Carrier with the SuperMini plugged in">
  <img src="docs/img/hw/pcb-iso-bare.png" width="48%" alt="Bare carrier: electronics between the socket rows">
</p>
<p align="center">
  <img src="docs/img/hw/pcb-top.png" width="30%" alt="Top">
  <img src="docs/img/hw/pcb-bottom.png" width="30%" alt="Bottom">
</p>

> [!WARNING]
> **Status: design verified in software only.** The schematic passes ERC and the layout passes DRC
> and schematic parity with **zero errors and zero warnings** (reports in `kicad/erc.json` and
> `kicad/drc.json`), and the firmware already in this repository works with it unchanged.
> But no board has been made or tested yet. Build the first one with a current-limited supply and
> follow the bring-up checklist below before you connect it to the air conditioner.

## What it fixes

| Problem with the hand-wired tap | How the carrier solves it |
|---|---|
| The SuperMini has **no EN pin**, so the boot-delay capacitor from the build guide cannot be fitted, and the ESP can brown out or boot oddly while the AC's 5 V rail ramps up at power-on. | **U3 (LM809, 4.38 V)** holds **U2 (TPS22918 load switch)** off until the 5 V rail has been above 4.38 V for at least 140 ms (240 ms typical). U2 then ramps the module's 5 V in about 5 ms. The module only ever sees a clean, monotonic power-up. |
| Wi-Fi TX bursts (≈ 350 mA peaks) through long thin wires dip the supply. | **C1 100 µF** reservoir right at the module's 5 V pin. The load switch's soft start keeps the inrush into it at about 75 mA, so it does not disturb the AC's own logic either. |
| Loose wires and protoboard joints. | One JST-XH 3-pin connector (`5V / REC / GND`) and a pre-crimped pigtail to the tap points on CN1. |
| The wire to the AC is the board's exposed node. | **D2 (PESD5V0S1BA)** ESD clamp on REC, placed right at the connector. |
| No easy way to probe. | **TP1** on the bottom for REC. +5V, GND and 3V3 are on the socket solder joints. |
| Antenna detuning by nearby copper. | The board ends just past the last pin row. There is a copper keep-out under the module's antenna end, and the chip antenna overhangs the board edge. |
| Flashing over USB means desoldering. | The module sits in **female headers**: unplug it, flash it over USB, plug it back. Normal updates are OTA. |

## Schematic

![Schematic](docs/img/hw/schematic.svg)

PDF: [`docs/rec-tap-carrier-schematic.pdf`](docs/rec-tap-carrier-schematic.pdf)

### How it works

The **receive and transmit paths** are the same circuit as the hand-wired version, explained in
[hardware.md](../docs/hardware.md):

- **RX:** D1 (BAT54WS) has its cathode on REC, and R1 (10 k) pulls GPIO4 up to 3V3.
  - REC low pulls GPIO4 to about 0.35 V. That is below the C3's V<sub>IL</sub> of 0.825 V.
  - REC high reverse-biases D1, so GPIO4 reads 3.3 V and the receiver output is never loaded.
- **TX:** GPIO5 drives Q1 (2N7002) through R2 (100 Ω). Q1 pulls REC low, open-drain. R3 (10 k) keeps Q1 off while the ESP boots. When idle, Q1 is off and D1 is reverse-biased, so the AC can't see the board at all.

The **power path** is new:

```
AC 5V ──J1──┬── C2 10µ ── C5 100n ──► U2 TPS22918 VIN ──► VOUT = +5V_SW ──► SuperMini 5V pin
            │                              ▲ ON          CT = 2.2 nF        C1 100 µF
            └──► U3 LM809 VCC ── RESET ────┘
```

| Item | Value | Basis |
|---|---|---|
| Release threshold | 4.38 V (4.25–4.50 V over temperature) | LM809 datasheet |
| Delay after threshold | 140 ms min / 240 ms typ | LM809 datasheet |
| ON input | V<sub>IH</sub> ≥ 1 V, abs max 6 V. The LM809's push-pull output drives it directly. | TPS22918 datasheet, §6.3 |
| Rise time with CT = 2.2 nF at 5 V | ≈ 5.4 ms (10–90 %) | TPS22918 datasheet, table 2 |
| Inrush into C1 | 100 µF × 4 V / 5.4 ms ≈ 74 mA | TPS22918 datasheet, eq. 9 |
| QOD pin | left open (quick discharge disabled) | TPS22918 datasheet, option 3 |
| Switch drop at 350 mA | 52 mΩ × 0.35 A ≈ 18 mV | TPS22918 datasheet, R<sub>ON</sub> |

The SuperMini's own 3.3 V LDO powers the ESP32-C3 from +5V_SW, and the carrier takes 3V3 back from
the module only for R1.

## Layout

| | |
|---|---|
| Size | 19.0 × 34.4 mm, 2 layers, 1.6 mm FR-4, 1 oz, rounded corners |
| Rules | 0.2 mm clearance, 0.25 mm signal and 0.5 mm power tracks, 0.6/0.3 mm vias. Fits any standard prototype fab. |
| Copper | GND pour on both layers, stitched. REC and the 5 V feed to C1 run on the bottom. |
| Antenna | No copper pour within 2.8 mm of the module's antenna end. The board edge sits 1.5 mm short of the module end. |
| Parts | All SMD on the top side, under the module. Height is 5.4 mm at most (C1), against 8.5 mm under the module on standard female headers. |
| Stack height | About 14 mm from the carrier's underside to the top of the USB-C connector |
| Coordinates | The origin is midway between the two pin rows, on the pin-1 row. The module's 5V/GND/3V3/GPIO4…0 column is on the right in the top view, with USB toward J1. |

## Files

| Path | What |
|---|---|
| [`kicad/`](kicad) | KiCad 10 project: `rec-tap-carrier.kicad_pro/.kicad_sch/.kicad_pcb`, the project symbol and footprint libraries, and the module's 3D model in `3d/` |
| [`fab/rec-tap-carrier-gerbers.zip`](fab/rec-tap-carrier-gerbers.zip) | Gerbers and Excellon drill files, ready to upload to a PCB fab |
| [`fab/rec-tap-carrier-bom.csv`](fab/rec-tap-carrier-bom.csv), [`BOM.md`](BOM.md) | Bill of materials |
| [`fab/rec-tap-carrier-pos.csv`](fab/rec-tap-carrier-pos.csv) | Pick-and-place file for PCB assembly services |
| [`3d/rec-tap-carrier.step`](3d/rec-tap-carrier.step) | Full assembly (board, parts, sockets, module) for enclosure design |
| [`docs/rec-tap-carrier-assembly-top.pdf`](docs/rec-tap-carrier-assembly-top.pdf) | Assembly drawing with reference designators |
| [`tools/`](tools) | The generators that produce all of the above (see *Rebuilding*) |

## Ordering and assembly

1. **PCB:** upload `fab/rec-tap-carrier-gerbers.zip` to any fab and choose 2 layers, 1.6 mm, HASL or ENIG. Any colour works.
   - To have it assembled, add `rec-tap-carrier-bom.csv` and `rec-tap-carrier-pos.csv` and check the rotations in the fab's preview, especially U2, U3, Q1 and both diodes.
2. **Hand assembly**, in this order:
   1. U2, U3, Q1 (pin 1 dot or triangle on the silk).
   2. D1 and D2. **D1's cathode band faces left in the top view** (pad 1, toward the REC net). D2 is bidirectional.
   3. The passives.
   4. C1, with **+ toward the right-hand socket**.
   5. J1.
   6. Last, the two female headers. Plug the module into them while soldering, so they stay straight and parallel.
3. **Module:** solder its male headers with the long pins pointing down, then plug it in **with USB toward J1**. The square pad (pin 1) is the module's **5V** pin.
4. **Cable:** use a 3-pin JST-XH pigtail. Pin 1 is 5 V, pin 2 is REC and pin 3 is GND. Each is printed next to J1 and on the bottom. Connect them to the same points on the AC's CN1 as in the [build guide](../docs/build-guide.md): take 5 V **on the connector side** of the receiver's 100 Ω filter.

### Bring-up checklist (first board)

1. Without the module, power J1 from a 5 V bench supply with a 100 mA limit.
   - Supply current is well under 1 mA; the two ICs draw tens of µA.
   - +5V_SW, the square socket pad, comes up 0.15–0.3 s after the supply is switched on.
2. Lower the supply to 4.2 V: +5V_SW drops out. Raise it back above 4.5 V: +5V_SW returns after the delay.
3. Plug in the module flashed with `esphome/ac-sniffer.yaml`. It should draw roughly 20–80 mA, with short peaks during Wi-Fi transmit.
4. On REC (TP1), the idle level is the receiver's high level. Pressing the remote produces bursts in the ESPHome log. On the AC, use the same check as in the build guide.
5. Flash `esphome/ac-controller.yaml` (it uses GPIO4 and GPIO5, as this board does) and test sending.

> [!NOTE]
> Don't connect USB while J1 is powered. On SuperMini boards USB VBUS feeds the 5V pin, sometimes
> without a diode, and the load switch's body diode could then back-feed the AC's 5 V rail.
> Unplug J1, or flash over the air.

## Rebuilding

Everything in `kicad/`, `fab/`, `3d/` and `docs/img/hw/` is generated from four reviewable scripts.
The scripts are the source of truth. Opening the project in KiCad and editing it is also fine.

```bash
bash hardware/tools/build.sh            # KiCad 10 in the default per-user location
bash hardware/tools/build.sh "C:/Program Files/KiCad/10.0"
```

| Script | Does |
|---|---|
| `tools/gen_schematic.py` | Pulls the symbols from the stock KiCad libraries and writes the schematic, the project symbol library and the library tables |
| `tools/gen_module3d.py` | Writes the SuperMini envelope model, as `.wrl` for the KiCad viewer and `.step` for MCAD |
| `tools/gen_pcb.py` + `tools/routes.py` | Uses KiCad's own `pcbnew` API to build the socket footprint, place the parts, route them, pour GND and set the keep-out. Nets come from the schematic's netlist. |
| `tools/make_bom.py` | Writes the grouped BOM (CSV and Markdown) |

`build.sh` then runs ERC, DRC with schematic parity, and the Gerber, drill, position, STEP, PDF,
SVG and render exports.
