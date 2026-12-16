# Troubleshooting

Every one of these happened on the first build.

| Symptom | Cause | Fix |
|---|---|---|
| ESP reads a constant LOW; `REC line (debug)` stuck `on`; the AC still works with its remote | Soldered to the **wrong pad**: the middle pad of the REC1 footprint is GND | Measure (Ω, unplugged) and move to the real REC pad (`R`) or the CN1 REC wire |
| ESP reads a constant LOW **and** the AC no longer responds to its remote | Receive path **loads** REC (resistor divider), or Q1 is reversed (body diode) | Replace the divider with the Schottky + 10k pull-up. Check 2N7000 orientation: S-G-D, flat side facing you |
| ESP boots on a phone charger but not in the AC; 5V reads ~3.5V under load | ESP fed **after the receiver's 100 Ω filter resistor** | Take 5V from the connector side; keep C1 at the ESP |
| Blue LED blinks once on power-up, then nothing; RST fixes it | Slow supply ramp, and the C3 latches up | 10 µF from EN to GND (C2) |
| Log shows nothing even though the line toggles | RX buffer too small: the C3 has 48 RMT RX symbols, a frame is ~212 | `rmt_symbols: 96`, `receive_symbols: 1024` |
| `Received LG` / `JVC` / `NEC` on every press | False positives: those decoders read only the first 32 bits | Ignore; use `dump: raw` or the `electra_ac` decoder |
| AC beeps but does the wrong thing / ignores some commands | Key byte or a field differs from your remote | Record your remote and compare byte-for-byte with what the component sends (`Sending:` log line) |
| Frames sent from HA are not received back on GPIO4 | Transmit timing or carrier wrong | `carrier_duty_percent: 100%`, `inverted: false` on GPIO5 |
| HA state jumps after someone uses the remote | Expected: the remote sends its own complete state | See [protocol.md → limitation](protocol.md#known-limitation-the-remote-keeps-its-own-state) |
| Device goes `unavailable` many times a day | Weak Wi-Fi inside the unit (-90 dBm) | `power_save_mode: none`, then an external antenna; see [hardware.md → Wi-Fi](hardware.md#wi-fi-inside-the-unit) |
| Garbage on the display or random beeps at ESP boot | TX pin toggles at boot (classic ESP32 strapping pins) | Use a non-strapping pin for the gate; keep R3 |

## Debug tools

- **`REC line (debug)` binary sensor** (sniffer config): a live view of the line in Home Assistant. It's the fastest
  way to tell "wiring problem" from "decoding problem".
- **Loop-back:** anything the ESP transmits is also received on GPIO4, so `Sending:` immediately followed
  by an identical `Received:` proves the whole injection path.
- **`tools/electra_frame.py`:** decodes raw logs and hex frames, and builds frames and raw timing
  lists for `transmit_raw`.
