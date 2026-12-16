# Protocol: Electra / YKR 104-bit

The unit speaks the **Electra / YKR** family protocol, used by Electra, Tadiran and Tornado remotes and
by the Chinese OEMs that build for those brands. ESPHome has no built-in `climate_ir` platform for it,
hence the small `electra_ac` component in this repo.

Everything below was measured on the REC line, which carries the already-demodulated signal. Over IR the
same frame is carried on a ~38 kHz carrier.

## Timing

| Element | Duration | Notes |
|---|---|---|
| Header mark | 9100 µs | REC pulled low |
| Header space | 4600 µs | |
| Bit mark | 530 µs | every bit starts with this |
| `0` space | 650 µs | |
| `1` space | 1760 µs | |
| Stop mark | 530 µs | after bit 104 |
| Frame gap | ≥ 30 ms | |

The component decodes with ESPHome's default `tolerance: 25%`, and every captured frame landed well
inside it. One frame is **13 bytes = 104 bits, LSB first**, and lasts about 150–250 ms, depending on how many
`1` bits it has. It is a single burst with no repeat. That's ~212 mark/space items, which is why the
ESP32-C3 needs `rmt_symbols: 96` + `receive_symbols: 1024`. Its default RX buffer is 48 symbols.

## Frame layout

The remote always sends its **complete state** (mode, setpoint, fan, power), plus which key was
pressed. There are no incremental "temp +1" commands. That's what makes it practical to control and to
mirror in Home Assistant.

| Byte | Bits | Meaning | Values |
|---|---|---|---|
| 0 | 7..0 | constant | `0xC3` |
| 1 | 7..3 | setpoint, whole degrees − 8 | 16 °C → `0x40` … 23 °C → `0x78` … 30 °C → `0xB0` |
| 1 | 2..0 | vertical swing | not decoded yet (0 in all captures) |
| 3 | 7 | +0.5 °C | `0x80` |
| 4 | 7..5 | fan | `001` high, `010` medium, `011` low, `101` auto |
| 6 | 7..5 | mode | `001` cool, `100` heat ✔; `000` auto, `010` dry, `110` fan (from the protocol family, not verified here) |
| 9 | 5 | power on | `0x20` |
| 9 | 4 | set together with power in **heat** | `0x10` |
| 11 | 7..0 | key pressed | `00` temp up, `01` temp down, `04` fan, `05` power, `06` mode |
| 12 | 7..0 | checksum | `(byte0 + … + byte11) & 0xFF` |

Bytes 2, 5, 7, 8 and 10 were `0x00` in every capture. On other remotes of the family they hold
timer, sleep, turbo, iFeel and light flags.

**"Off" still carries the mode and setpoint.** Byte 9 = `0x00`, everything else is unchanged. When the unit is
turned back on it resumes the same mode. The component remembers the last active mode for this.

## Captured frames

All of these came from the original remote and were decoded live on the ESP. Every checksum is
valid. You can reproduce any line with `python tools/electra_frame.py decode <bytes>`.

| Frame | Power | Mode | Set | Fan | Key |
|---|---|---|---|---|---|
| `C3 78 00 00 A0 00 80 00 00 30 00 05 90` | on | heat | 23.0 | auto | power |
| `C3 78 00 00 A0 00 80 00 00 00 00 05 60` | **off** | heat | 23.0 | auto | power |
| `C3 78 00 80 40 00 80 00 00 30 00 00 AB` | on | heat | **23.5** | medium | temp up |
| `C3 78 00 00 40 00 80 00 00 30 00 01 2C` | on | heat | 23.0 | medium | temp down |
| `C3 70 00 80 A0 00 80 00 00 30 00 01 04` | on | heat | 22.5 | auto | temp down |
| `C3 70 00 00 A0 00 80 00 00 30 00 01 84` | on | heat | 22.0 | auto | temp down |
| `C3 68 00 00 A0 00 80 00 00 30 00 01 7C` | on | heat | 21.0 | auto | temp down |
| `C3 60 00 80 A0 00 80 00 00 30 00 01 F4` | on | heat | 20.5 | auto | temp down |
| `C3 78 00 00 20 00 80 00 00 30 00 04 0F` | on | heat | 23.0 | **high** | fan |
| `C3 78 00 00 A0 00 80 00 00 30 00 04 8F` | on | heat | 23.0 | **auto** | fan |
| `C3 78 00 00 60 00 20 00 00 20 00 06 E1` | on | **cool** | 23.0 | **low** | mode |
| `C3 78 00 00 A0 00 80 00 00 30 00 06 91` | on | **heat** | 23.0 | auto | mode |
| `C3 70 00 00 A0 00 80 00 00 00 00 05 58` | **off** | heat | 22.0 | auto | power |

Note the cool-mode frame: byte 9 is `0x20` (power only), while in heat it is `0x30` (power + heat flag).

The first frame the component ever sent from Home Assistant was heat, 24 °C, fan auto, key=power. The ESP received
the same frame back, intact, off the REC line one second later, and the AC beeped and turned on:

```
Sending:  C3 80 00 00 A0 00 80 00 00 30 00 05 98
Received: C3 80 00 00 A0 00 80 00 00 30 00 05 98
```

## How the fields were found

1. With the sniffer config ([`esphome/ac-sniffer.yaml`](../esphome/ac-sniffer.yaml), `dump: all`), each press
   printed a raw timing dump. ESPHome also printed `LG` and `JVC` matches. Those are **false positives**:
   those decoders only read the first 32 bits and accept the 9 ms header.
2. The raw dumps were converted to bytes ([`tools/electra_frame.py raw`](../tools/electra_frame.py)).
   The fixed `0xC3` first byte and a last byte equal to the sum of the others identified the Electra
   family immediately.
3. **One button at a time**, with a few seconds between presses, and diffing consecutive frames:
   - temp up/down changed byte 1 in steps of `0x08` = 1 °C. The first "up" press only flipped
     bit 7 of byte 3: the remote steps in **half degrees**.
   - fan presses rotated byte 4's top 3 bits, and mode presses byte 6's.
   - the power key toggled byte 9 between `0x30` and `0x00`.
   - byte 11 changed with *which* key was pressed, even when the resulting state was the same.
4. The component was then written so its encoder reproduces **every captured frame bit-for-bit**. This
   is checked by `electra_frame.py`'s encoder, which uses the same rules.

## The "key" byte

The remote reports which key produced the frame. The unit appears to use it for its beep and display
behaviour. The component fills it in the same way the remote would, by comparing with the last
state: power change → `05`, mode change → `06`, fan change → `04`, lower setpoint → `01`, otherwise
`00`.

## Known limitation: the remote keeps its own state

The physical remote doesn't know what Home Assistant changed. Its LCD keeps its own idea of the state and
sends that complete state on the next press. So if HA set 24 °C and someone presses "temp down" on a
remote that still shows 23 °C, the AC goes to **22.5 °C**, and HA follows, because it decodes that frame.
This is inherent to every IR-controlled AC, and the two-way sync at least keeps HA truthful.
