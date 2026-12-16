# Bill of materials - REC-tap carrier v1.0

Generated from the schematic by `hardware/tools/make_bom.py`. CSV for ordering: [`fab/rec-tap-carrier-bom.csv`](fab/rec-tap-carrier-bom.csv). Placement file: [`fab/rec-tap-carrier-pos.csv`](fab/rec-tap-carrier-pos.csv).

## On the board

| Qty | Ref | Value | Description | Footprint | MPN / alternatives | Notes |
|---:|---|---|---|---|---|---|
| 1 | C1 | 100u | Aluminium electrolytic, SMD 6.3x5.4 mm | `CP_Elec_6.3x5.4` | 100uF 10V 6.3x5.4 SMD electrolytic | Wi-Fi TX reservoir, inrush ~75 mA through U2 |
| 1 | C2 | 10u | MLCC X5R | `C_0805_2012Metric` | X5R 10V 0805 |  |
| 1 | C4 | 2n2 | MLCC X7R | `C_0603_1608Metric` | X7R 25V 0603 | CT: ~5.4 ms rise at 5 V (TI table 2) |
| 1 | C5 | 100n | MLCC X7R | `C_0603_1608Metric` | X7R 16V 0603 |  |
| 1 | D1 | BAT54WS | Schottky diode 30 V, SOD-323 | `D_SOD-323` | BAT54WS (alt: 1N5819WS) | cathode on REC: never loads the line |
| 1 | D2 | PESD5V0S1BA | Bidirectional ESD/TVS diode, VRWM 5 V, SOD-323 | `D_SOD-323` | Nexperia PESD5V0S1BA | ESD on the wire that leaves the board |
| 1 | J1 | AC CN1 tap | JST XH 3-pin vertical header, 2.50 mm | `JST_XH_B3B-XH-A_1x03_P2.50mm_Vertical` | JST B3B-XH-A | 1=+5V 2=REC 3=GND |
| 1 | Q1 | 2N7002 | N-MOSFET 60 V, logic-level, SOT-23 | `SOT-23` | 2N7002 (alt: BSS138) | open-drain injection on REC |
| 2 | R1 R3 | 10k | Resistor 1 % | `R_0603_1608Metric` | 1% 0603 |  |
| 1 | R2 | 100 | Resistor 1 % | `R_0603_1608Metric` | 1% 0603 |  |
| 1 | U1 | ESP32-C3_SuperMini | ESP32-C3 SuperMini module (plugs into 2x 1x08 female headers) | `ESP32-C3_SuperMini_Socket` | ESP32-C3 SuperMini + 2x PinSocket 1x08 2.54 mm | GPIO4 = remote_receiver, GPIO5 = remote_transmitter |
| 1 | U2 | TPS22918DBV | Load switch 5.5 V / 2 A, adjustable rise time | `SOT-23-6` | TPS22918DBVR |  |
| 1 | U3 | LM809M3-4.38 | Reset supervisor 4.38 V, push-pull active-low, SOT-23 | `SOT-23` | LM809M3X-4.38/NOPB (alt: MAX809MEUR) (LCSC C544520) | push-pull active-low RESET, 4.38 V, 240 ms |

## To finish the assembly

| Qty | For | Item | Notes |
|---:|---|---|---|
| 2 | (U1) | 1x08 female header - 2.54 mm female header, 8.5 mm tall | solder to the carrier; the module plugs in |
| 1 | (U1) | 2x 1x08 male header - comes with the SuperMini | solder to the module, long side down |
| 1 | (J1 mate) | XHP-3 + 3x SXH-001T-P0.6 - JST XH housing + crimp contacts | or a pre-crimped 3-pin XH pigtail |
| 2 | (H1 H2) | M2 x 5 screw + M2 nylon standoff - mounting | optional; double-sided foam tape works too |

Unique line items on the board: **13**, placements: **14** (all SMD on the top side except J1 and the two headers). Passives are 0603 except C2 (0805).
