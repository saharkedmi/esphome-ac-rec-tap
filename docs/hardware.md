# Hardware: tapping the REC line

![wiring](img/wiring.svg)

> [!TIP]
> The same circuit, plus a power-good soft start, bulk capacitor and ESD clamp, is available as a
> plug-in PCB for the ESP32-C3 SuperMini: see [`hardware/`](../hardware/README.md).

## Why the REC line

Many split ACs, especially older units and OEM boards made in China, have **no service, UART, CN-WIFI or "smart kit" connector**. There's no
UART to talk to and no Wi-Fi module footprint. The usual workaround is an IR LED glued in front of the
unit. It works, but it is one-way, it is visible, and it cannot see what the family does with the
original remote.

Every IR-controlled indoor unit has a weak point we can use instead. The IR receiver
module (a VS1838 / TSOP-style 3-pin part) demodulates the 38 kHz light into a clean **baseband
digital signal**, and passes it to the display/main MCU on a single wire, usually labelled **REC**,
**IR** or **RX**. Electrically it is:

- **Open-collector-like with a weak pull-up.** It idles at the receiver's supply (5V here) and the receiver pulls it
  to 0V for every IR "mark".
- **Already demodulated.** There is no carrier on it, only the protocol's mark/space timing.

If we **listen** on that wire, we see every remote press as a ready-made frame. If we **pull it low ourselves**
with the same timing, the MCU cannot tell us apart from the real receiver. Both directions use one
wire. There is nothing optical, no line-of-sight and no visible hardware.

## The unit this was built on

| | |
|---|---|
| Indoor unit | ~7–8 year old wall split, Israeli market (Electra/Tadiran-family remote) |
| Display PCB | Changzhou OEM `SX-FA1-D-V3` / `SW-F81-D-03` |
| Wiring diagram | `113266070005` |
| Receiver | 3-pin module on a small receiver panel, wired to the display PCB through **CN1** |
| Unpopulated footprint | **REC1** on the display PCB, pads marked `+`, (unmarked middle), `R` |
| CN1 wires | orange `+5V`, brown `GND`, yellow `REC` |

Other units differ in labels, but the topology is almost always the same: a receiver with three pins
(VCC / GND / OUT), a little RC filter on its supply, and OUT going to the MCU.

## Bill of materials

| Ref | Part | Value / type | Why |
|---|---|---|---|
| U1 | ESP32-C3 SuperMini (or any ESP32) | | Wi-Fi, ESPHome, RMT peripheral for precise timing |
| D1 | Schottky diode | 1N5819 / 1N5821 / BAT85 / SS14 | Lets the ESP **read** REC without loading it |
| R1 | Resistor | 10 kΩ | Pull-up for GPIO4 to 3.3V |
| Q1 | N-MOSFET | 2N7000 (or BSS138) | Open-drain **write** onto REC |
| R2 | Resistor | 100 Ω – 1 kΩ | Gate series resistor |
| R3 | Resistor | 10 kΩ | Gate pull-down: Q1 stays off while the ESP boots |
| C1 | Electrolytic | 220–470 µF, ≥10V | Bulk reservoir for Wi-Fi TX peaks (~300 mA) |
| C2 | Ceramic / tantalum | 10 µF | EN-to-GND delay: clean boot on a slow 5V ramp |

Total cost is well under $5 plus the ESP.

## Receive path: why a diode and not a divider

The obvious way to bring a 5V signal to a 3.3V pin is a resistor divider (1 kΩ series / 2 kΩ to GND).
**It does not work here, and the reason matters.**

The receiver's output pull-up is weak, typically **20–50 kΩ inside the module**. A 1k+2k divider is a
permanent **3 kΩ load to GND**. Against a 30 kΩ pull-up that divides the idle level down to ~0.5V.
The result is that:

- the ESP reads LOW all the time (no edges, nothing to decode), and
- **the AC stops responding to its own remote**, because the MCU also sees a line stuck low.

The fix is to never load the line when it is idle:

```
REC ──|◄── GPIO4 ──[10k]── 3V3
    cathode  anode
```

- **REC high (5V):** D1 is reverse-biased. GPIO4 sits at 3.3V from R1. The REC line sees only diode
  leakage, which is negligible.
- **REC low (receiver or Q1 pulls it to 0V):** D1 conducts. GPIO4 sees ≈ 0.25V (Schottky Vf), a
  solid LOW. The receiver now sinks an extra 0.33 mA through R1, which is trivial for its output stage.
- The ESP pin never sees more than 3.3V, so no level shifter is needed.

A plain 1N4148 also mostly works. Its 0.6–0.7V Vf is close to the ESP's V_IL max, so prefer a
Schottky. The big 1N5821 is fine electrically: its extra capacitance doesn't matter at 500 µs pulses.
Just insulate its thick legs.

## Transmit path: open-drain injection

Q1's drain goes straight on REC, its source to GND, and its gate is driven from GPIO5 through R2, with R3 holding it off.

- **GPIO5 LOW → Q1 off:** the line belongs to the receiver. The 2N7000 off-state leakage is in the nA range.
- **GPIO5 HIGH → Q1 on:** REC is pulled to ~0V, exactly like an IR mark.

ESPHome's `remote_transmitter` must output **baseband** pulses: `carrier_duty_percent: 100%`. With
the default 50% duty it would chop each mark into 38 kHz, which is what an IR LED needs but garbage on a
demodulated line.

There is no bus contention. Both the receiver and Q1 can only *pull down*, so if someone presses the
remote while we transmit, the worst case is one corrupted frame (bad checksum, ignored), never
a short.

Pinout check: 2N7000 in TO-92, flat side facing you, legs down: **S – G – D** left to right. A reversed
part leaves the body diode across the line, which then sits at ~0.7V.

## Power: take 5V before the filter resistor

Our first attempt took 5V from E1, the 47 µF capacitor next to the receiver, because it was the
easiest pad to reach. The ESP brown-out-looped. Under load the rail read **3.5V**.

The cause was a **100 Ω resistor** between CN1's 5V and E1. Together they form an RC filter that keeps
supply noise out of the IR receiver. It is designed for a few mA. At 100 Ω every 10 mA drops 1V, and
an ESP32 draws 80–100 mA average and ~300 mA peaks during Wi-Fi TX.

- Take the ESP's 5V from **CN1 orange (the connector side of the 100 Ω)**. Leave the resistor and E1 in place
  so the receiver stays filtered.
- Put C1 right at the ESP's 5V/GND pins.
- Measure under load, with Wi-Fi running. It should stay above about 4.7V.

If the main board's 5V itself sags, use the 12V relay/stepper rail through a tiny buck converter
(Mini-360 / MP1584 set to 5V) instead, or an isolated HLK-PM01 on the mains terminals as a last resort.

## Boot: the EN capacitor

On the bench (phone charger) the C3 booted fine. Inside the AC it hung after one blink of the LED, and
only a press of **RST** brought it up. The AC's supply ramps slowly while it charges C1 and the unit's own
capacitors, and the ESP32-C3 can latch up in a half-powered state. **C2 (10 µF EN→GND)** holds the chip
in reset until the rail is stable. It is mandatory if you want the controller to survive a power cut.

## Find the right pad before you solder

The unpopulated REC1 footprint looked like the obvious place to tap, and the **middle pad is GND**, not
signal. Our first build had both the divider and Q1's drain soldered to it. The symptoms were confusing:
the ESP read a constant LOW, but the AC still worked with its remote, because the real REC line was
never touched.

With the unit **unplugged** and caps discharged, measure resistance:

1. Each footprint pad against CN1 **brown (GND)**. The one at ~0 Ω is GND.
2. Each remaining pad against CN1 **yellow**. The one at ~0 Ω is REC (here: the pad marked `R`).
3. The last pad against CN1 **orange**: 0 Ω, or ~100 Ω if it sits after the filter resistor.

Use the Ω range, not the continuity beeper. Many beepers also beep at 20–50 Ω and hide exactly the
filter resistor you need to know about.

## Before closing the unit

Run these with the AC powered and the ESP running:

| Probe | Expected |
|---|---|
| REC to GND, idle | ≈ 5V |
| GPIO4 to GND, idle | ≈ 3.3V |
| GPIO5 to GND, idle | 0V |
| ESP 5V pin under Wi-Fi load | ≥ 4.7V |
| The **original remote** still works | **must** |
| ESPHome log shows frames when you press the remote | yes |

## Wi-Fi inside the unit

The board sits inside a plastic shell near the ceiling, next to the heat exchanger and metal brackets.
Expect a poor signal. We measured **-88 to -93 dBm** on a C3 SuperMini with a ceramic chip antenna, two rooms
from the router. That gave dozens of short disconnects a day. Things that helped, in order of effect:

1. **An external antenna.** Use an ESP32 board with a u.FL connector and a 2.4 GHz antenna on an SMA
   bulkhead through the plastic shell. Or replace the chip antenna with a 31 mm quarter-wave wire led out of the
   housing.
2. `power_save_mode: none`.
3. `output_power` up to 20.5dB, **only** once the 5V feed is fixed. Raising TX power on a sagging rail
   causes resets instead of better range.

The protocol side is not sensitive to any of this. A dropped Wi-Fi link only means HA can't send
commands during the drop. The AC keeps working normally with its remote.

## Safety

- **Unplug the AC from the wall** before opening it. "Off" on the remote is not off. The main board shares the
  enclosure with 230V, and the indoor fan capacitor can hold a charge.
- Everything in this project is on the low-voltage display side. Do not take power from anything on
  the mains side unless you know exactly what you're doing.
- **Never connect USB to the ESP while it is powered by the AC.** You would be tying two 5V supplies
  together. Flash on the bench, then use OTA and the Wi-Fi logs.
- This modifies the appliance. It may void the warranty. You do it at your own risk.
