# ESP32-S3 iPod (5th gen) — Replacement Mainboard Project Plan

Status: **v0.3 — single MCU, SPI panel, SD 4-bit, BT header reserved, USB DAC in scope**
Target: iPod Video 5G/5.5G (4G as variant) · Stack: ESP-IDF 5.5.3 + ESP-ADF v2.8 · LVGL 9.6

---

## 0. Objectives (in priority order)

1. **Audio quality.** Measurable, not aspirational: THD+N, SNR, **output impedance < 0.5 Ω**
   (driving sensitive hybrid IEMs), crosstalk, and "the display is not audible".
   Reference load: **KZ ZSN Pro (~24 Ω, ~112 dB/mW)** — a noise-and-impedance problem, not a
   power problem. See `docs/audio.md` §0 and §8.
2. **A pleasant, distraction-free listening experience** — and it must *feel* fast: wheel to
   pixels < 50 ms p95, 60 fps scrolling, < 150 ms to pause, < 1.2 s cold boot, < 300 ms resume.
   Screen off while playing, wheel-as-volume, no dialogs, no account. See `docs/audio.md` §11
   and `docs/ui.md` §2.
   **The bar: clearly better than Apple Music on a phone with wireless earbuds** — on sound *and*
   on feel. That is the abandonment criterion, so it is a P1 gate, not a P5 hope.
3. **Bring new life to this specific family of devices** — 5G first, then 4G, then 3G;
   Nano 3G evaluated (verdict in §1.1). Reuse is the *point*, not an accounting exercise:
   keep the object, keep its feel, keep the original parts restorable. See `docs/audio.md` §12.
4. **Everything else** — USB DAC, apps, emulators — is optional and must never compromise 1–3.

If a feature in this document conflicts with those four lines, those four lines win.

## 0.1 Scope of v0.3

| Decision | v0.3 |
|---|---|
| Main MCU | ESP32-S3-WROOM-1 **N16R8** (32 usable GPIO) |
| Display | **2.0" 240×320 IPS, ST7789, 4-wire SPI** (landscape = 320×240) — sized for the **4G window**; the 5G variant takes the 2.4" version of the same panel |
| Storage | microSD, **SDMMC 4-bit**, reachable through the printed bezel |
| Connector | **USB-C only** (no 30-pin on the board) + a **6-pad pogo strip** for line-out / iAP / 3V3 — §7.1 |
| Bluetooth | **not populated**, but a **5-GPIO footprint reserved** (power/reset on the expander) — which only fits *because* the display is SPI |
| USB | **MSC + UAC composite — v1 scope, locked**: disk *and* soundcard at once |
| UI | data-driven and **themed from the first screen**; reinterpretation, not a clone; 3 built-in themes — `docs/ui.md`. The Rockbox `.wps` importer is **v2** |
| Click & haptics | **silent by default**; **ERM** haptics + optional piezo clicker, both switchable (no LRA/DRV2605) |
| Library | ~80 GB, FLAC/MP3 (no ALAC), changes monthly; **playlists (M3U8) + favourites**, no ratings |
| Wi-Fi | **compiled in, off by default**; no antenna work on rev A — test with the module's own antenna in the case, revisit later |
| Pin budget | **~26 / 32** on the 4G — the five buttons arrive inside the wheel packet, so no button GPIOs |

The two changes from v0.1 that this buys: the RF/two-MCU architecture is gone, and the
pin pressure that forced "either 4-bit SD or a BT option" is gone too. What it costs:
display bandwidth (details in §4.1) — the plane you are trading is full-screen
animation, not the UI.

---

## 1. Target generation

**Build for the 4th gen first** (a thick 4G mono donor), then the 5G, then 3G — one design
core, a per-generation layout.

Why 4G first is not a compromise:

- **Space.** 14.5 mm thick instead of 11 mm, and the 1.8" hard drive comes out — a 2 000–2 500 mAh
  cell fits where the 5G can take 1 000–1 500. That is the difference between "6–10 h" and
  **"12–16 h"** of playback, on the same firmware and current draw.
- **Simpler input.** On the 4G the five switches arrive **inside the wheel packet** (byte 2),
  decoded by the same 8-pin flex protocol — no button GPIOs, no button lines on the expander.
  The 5G moved the switches onto extra flex pins, which is *more* work, not less.
- **The stock jack board can be kept whole**: jack, plug detect, 4th contact, clicker piezo and
  the wheel connector all live on it, and our board mates to its 8-pin flex.
- **Same dock connector, same wheel, same 30-pin accessories.**

The 5G then becomes the *thin* variant: same core, 2.4" panel, switches read from pins.

### 1.1 Scope: one design core, a family of iPods

Reviving several generations is an **architecture** question, not a PCB-format question.
A stackable "core + carrier" was considered and rejected: the 5G stack is
bezel → panel → board → battery with ~1–2 mm of spare height, and a mezzanine connector
costs 3–5 mm. So: **one schematic core, one firmware with a per-board abstraction, and
per-generation layouts** that differ only at the edges (connectors, outline, panel size).

| Generation | Feasibility | What differs | Order |
|---|---|---|---|
| **4G / 4G mono** | **primary** | **14.5 mm thick**, 2" window → **2.0" 240×320** (40.8 × 30.6 mm) fits; switches arrive **in the wheel packet**; stock jack board kept whole; bottom edge carries the jack *and* the dock (61 × 14.5 mm — still enough for USB-C + µSD: ~48 mm of 61) | **1** |
| **5G / 5.5G (Video)** | second | **11 mm** (so a smaller cell), 2.5" window → 2.4" panel, switches on extra flex pins, USB charging | 2 |
| **3G** | yes, more work | **4 buttons above the wheel** (not on it), 160×128 mono, **FireWire 12 V charging** in the dock — must be ignored safely, not used; oldest, most brittle flexes | 3 |
| **Nano 3G** | **no** | 2" 240×320 @204 ppi, **6.5 mm thick**, ~280 mAh class cell, hold switch on the bottom. Arithmetic: an S3-WROOM module alone is 3.1 mm, plus 0.8 mm PCB plus a 3.5 mm cell = **7.4 mm > 6.5 mm**. Even an S3-MINI-1 (2.4 mm) lands at ~6.7 mm with no room for the panel stack, and no SD card fits alongside a cell that could run a player | — |

What that means for the 4G build, today:

- Keep the display path **panel-agnostic** (SPI + `esp_lcd` + a board-level panel descriptor),
  so a 2.0" panel for a 4G window is a config change, not a rewrite.
- Keep wheel/button/battery/dock wiring in the **board variant** (`bsp/boards/ipod5g`), not in
  the drivers — we already do this for `sim`, which is the same mechanism.
- Nothing 4G-specific in the schematic: the 5G variant reuses the S3/codec/PMIC/SD/USB blocks
  verbatim and only redraws the edge zone and the panel.
- The wheel driver needs **two modes**: `buttons_in_packet` (4G, and 3G if the protocol matches)
  and `buttons_on_gpio` (5G), selected by the board variant — the decoder itself is the same.
- **Reversible by design** (see `docs/audio.md` §12): print replacement plastic parts rather
  than cutting the originals, and keep the donor board so the device can be restored.

| | 3G | 4G / 4G color | **5G / 5.5G** |
|---|---|---|---|
| Input | Touch wheel + 4 buttons above it | Click wheel, 5 switches | Click wheel, 5 switches |
| Wheel switches routed | mainboard | via headphone/jack board | wheel flex, extra pins |
| Display | 160×128 mono | 160×128 mono / 220×176 color | 320×240 color, 2.5" (replaced) |
| Charging | FireWire 12 V (+USB) | USB 5 V | USB 5 V |
| Donors | scarce | medium | **most common / cheapest** |

---

## 2. Architecture

```
   30-pin dock ──┬── USB D+/D- ──────────────┐  (MSC + UAC composite)
   (reused)      ├── 5 V ──────────┐         │
                 ├── Line out L/R ──┼──┐      │
                 ├── iAP UART ──────┼──┼──┐   │
                 └── accy-ID ───────┼──┼──┼───┘
                                    │  │  │
  ┌────────┐   ┌────────────────────┴──┴──┴──────────────────────┐
  │ Li-po  │──▶│ charger (BQ24074) → 3V3 buck → rails + gauge    │
  │1.0–1.5A│   │                    └ load switch: wheel          │
  │    h   │   └──────────────┬───────────────────────────────────┘
  └────────┘                  │ 3V3
                   ┌──────────┴─────────────────────────────────┐
  ┌───────────┐    │  ESP32-S3-WROOM-1-N16R8                    │
  │ clickwheel│───▶│  core 0: LVGL 9.6 UI + input               │
  │ (3V3)     │◀───│  core 1: ESP-ADF player + I²S              │
  └───────────┘    │  + library index, USB MSC/UAC, power mgmt  │
  ┌───────────┐    └──┬──────────────┬──────────────┬───────────┘
  │ 5 buttons │───────┘              │              │
  │ hold      │   (TCA9535 I²C       │              │
  │ jack det. │    expander)         │              │
  │ VBUS sense│                      │              │
  └───────────┘            ┌─────────┴─────┐  ┌─────┴──────────┐
   ┌────────────────────┐  │ ES8156        │  │ microSD 4-bit  │
   │ 2.4" 240×320 IPS   │  │ + HP amp      │  └────────────────┘
   │ ST7789 · SPI DMA   │  │ → 3.5 mm jack │
   │ + BL PWM           │  │ → dock line-o.│  ┌────────────────┐
   └────────────────────┘  └───────────────┘  │ [DNP] BT hdr   │
                                              │ (unpopulated)  │
                     clicker piezo ← LEDC     └────────────────┘
```

---

## 3. Reuse matrix

| Part | Reuse? | Reality check |
|---|---|---|
| Case, bezel, metal back | **Yes** | No antenna keep-out needed → metal back becomes a heat spreader; freed volume goes to battery. Board traces the original outline, keeps dock/FPC/screw positions. |
| Hold switch | **Yes** | 2-position slide on its own flex; GPIO read + gate wheel 3.3 V. |
| 3.5 mm jack | **Yes** | Keep the **stock headphone/jack board** — jack, plug detect, 4th (remote) contact, clicker piezo; on 4G it also carries the wheel connector. |
| Click wheel | **Yes** | 8-pin flex, self-clocked 32-bit packets @ ~55 kHz, 96 positions/rev. 3.3 V supply, 2 pull-ups, GPIO-edge decoder. |
| Wheel buttons | Yes | 5G: discrete contacts on the wheel flex (probe matrix vs. 5 discrete). |
| Display | **No — new ST7789 panel** | §4. Stock 5G panel hides behind a BCM2724 and is 15-year-old TN. |
| Battery | **No — new cell** | 1 000–1 500 mAh (more room now); protection + NTC. |
| 30-pin dock | **No — replaced** | USB-C in the printed bezel; line-out / iAP / 3V3 to a 6-pad pogo strip (§7.1). The stock bezel and original board are kept, so the case stays untouched. |
| Clicker piezo | Yes | LEDC burst per detent + low-Rds(on) MOSFET. Cheap authenticity. |

---

## 4. Display: ST7789 on SPI

### 4.1 The trade you are making

320×240 at RGB565 = **150 KiB per full frame**.

| Interface | Pins | Raw bandwidth | Full-frame rate | Notes |
|---|---|---|---|---|
| **4-wire SPI** | **6** (SCL, MOSI, CS, DC, RST, BL) | 5.0 MB/s @40 MHz · 10 MB/s @80 MHz | ~34 fps @40 MHz · ~68 fps @80 MHz (theory), 40–50 real | panel of choice, $6–10, `esp_lcd` driver already in IDF |
| 8-bit i80 | 12 | ~20 MB/s @20 MHz | ~130 fps | needs an 8080-wired flex (ILI9341/9325-class) |
| 16-bit RGB | 20 | ~28 MB/s | 60 fps | **does not fit** (20 + 19 others = 39 > 32) |
| RGB332 | 12 | — | fast | 256 colours — a downgrade, no saving |

With LVGL partial refresh, an iPod UI is nowhere near full-frame: a scrolling list is a
320×40 band (25 KiB → 2.5 ms at 80 MHz), a Now Playing update is album art plus text.
**The only thing that hurts is full-screen animation** — Cover Flow being the obvious
one. Design decision: either drop Cover Flow, or animate it at ~30 fps with
pre-scaled art. Do not expect smooth 60 fps full-screen transitions through SPI.

Two bonuses of choosing ST7789 specifically: ESP-IDF ships `esp_lcd_panel_st7789.c`, so
the panel is a config job rather than a driver project; and 2.4" 240×320 IPS panels are
common, cheap, and available bare on FPC.

### 4.2 Panel requirement sheet

| Parameter | Target | Why |
|---|---|---|
| Panel | 2.4" **240×320 IPS**, ST7789V | rotate 90° → 320×240 landscape via MADCTL |
| Active area | 36.72 × 48.96 mm (→ 48.96 × 36.72 landscape) | stock window ≈ 50 × 37.5 → ~1 mm border/side, hidden by a gasket. 2.8" (56 × 42) won't fit |
| Interface | 4-wire SPI, **write-only** (no MISO, no RD) | 6 pins |
| SPI clock | 40 MHz safe default, validate 62.5/80 MHz | vendor timing specs are conservative; modules usually run 80 MHz |
| Backlight | **parallel LEDs, ≤ 80 mA**, or series + on-FPC driver | avoid adding a 12 V boost (height, EMI, cost) |
| I/O voltage | 3.3 V (or 1.8 V IOVCC + LDO) | check before layout |
| Thickness | **bare panel on FPC, ≤ ~2.0 mm** | a module with a breakout PCB (3–4 mm) breaks the stack |
| FPC | record the pinout; ≥ 12 pins, 0.5 mm pitch | vendors differ — document it, buy from one batch |
| Extras | **TE (tearing effect) output** if available | optional vsync-synced flush; costs 1 pin you don't have (§6) |
| Sourcing | buy 3+ of one batch, record P/N | one-off build; panels go EOL silently |

### 4.3 Mechanical

Stock LCD sits behind the bezel window with almost no clearance. Plan a printed
carrier (0.8 mm walls) + foam gasket positioning the panel to ±0.2 mm, FPC folded to a
board connector. **Print the carrier before routing the board** so connector position
and panel offset are measured, not guessed.

### 4.4 Firmware side

- `esp_lcd` SPI bus (SPI2/SPI3, DMA) + `esp_lcd_new_panel_st7789`, RGB565, `swap_xy` +
  `mirror` for landscape.
- LVGL 9.6 via `esp_lvgl_port`, `LV_DISPLAY_RENDER_MODE_PARTIAL`, two draw buffers of
  ~320×40 in **internal SRAM** (PSRAM for framebuffer/caches only).
- Backlight: LEDC PWM 200 Hz–2 kHz, gamma-corrected; display-off also gates the SPI
  clock and panel sleep-in command.
- No touch — the wheel is the only pointer (custom LVGL indev, encoder semantics).

---

## 5. Pin budget: why SPI unlocks the BT option

Base on direct GPIO, excluding display and BT: I²S codec 4 (BCLK, LRCK, DOUT, MCLK) ·
clickwheel 5 (SCK, MOSI, MISO, CFG1, WHEEL_PWR) · wheel BTN1 1 · I²C 2 · battery ADC 1
= **13**. Everything slow — 5 buttons, hold, jack detect, charger status/power-good,
USB VBUS sense, BT power/reset — goes on a **16-bit TCA9535** expander (2 I²C pins,
already counted). That upgrade is forced by UAC: VBUS sense pushes the slow-signal
count to 13, and the 8-bit TCA9534 tops out at 8.

| # | Display | SD | BT header | Direct pins | Spare |
|---|---|---|---|---|---|
| A | i80 (12) | 1-bit (3) | — | 28 | 4 |
| B | i80 (12) | 4-bit (6) | — | 31 | 1 |
| **C** | **SPI (6)** | **4-bit (6)** | — | **25** | **7** |
| **D** | **SPI (6)** | **4-bit (6)** | **5 GPIO** | **30** | **2** |
| E | SPI, CS tied low (5) | 4-bit (6) | 5 GPIO | 29 | 3 |
| — | i80 (12) + 1-bit SD (3) + BT | — | 5 | 33 | **✗** |
| — | i80 (12) + 4-bit SD (6) + BT | — | 5 | 36 | **✗** |

**Answer to the question that motivated v0.3: with i80 there is no arrangement that fits
a BT header at all — even 1-bit SD overflows. SPI is not a convenience, it is the only
display choice that leaves room for both 4-bit SD (and a UAC-capable board) and
Bluetooth.** SPI saves 6 pins; BT's GPIO cost is 5.

**BT footprint (unpopulated, row D):** 5 GPIO — `UART_TX · UART_RX · I2S_BCLK ·
I2S_LRCK · I2S_DIN` — plus `PWR_EN` and `RST` on the expander, and 3V3/GND. A
QCC5125-class module drops on; the S3 keeps volume/routing authority and AVRCP metadata
arrives on UART. Leave a 10-pin footprint and populate 5 + the two expander pins, so a
bidirectional module (adding `I2S_DOUT`) is a respin-free option if you spend a spare pin.

Trims for more margin: tie LCD CS low (**recommended** — the panel is alone on that bus,
`cs_gpio_num = -1`) → 3 spare; 1-bit SD → 6 spare; drop MCLK if you pick a codec that
accepts BCLK-as-MCLK.

---

## 6. GPIO allocation (draft)

Fixed by silicon: USB = 19/20 · UART0 = 43/44 · octal PSRAM = 35/36/37 · JTAG = 39–42
(give up, use USB-JTAG) · strapping = 0/3/45/46 · Wi-Fi-safe ADC = ADC1 (1–10) only ·
GPIO1 not brought out.

| Function | Pins |
|---|---|
| LCD: SCL, MOSI, CS, DC, RST, BL_PWM | 6 (5 if CS tied low) |
| microSD SDMMC 4-bit: CLK, CMD, D0–D3 | 6 |
| I²S codec: BCLK, LRCK, DOUT, MCLK | 4 |
| Clickwheel: SCK in, MOSI in, MISO out, CFG1 out, WHEEL_PWR | 5 |
| Wheel BTN1 (hardware wake from deep sleep) | 1 |
| I²C (codec, gauge, expander) | 2 |
| Battery sense (ADC1) | 1 |
| [DNP] BT footprint, GPIO part | 5 |
| **Total** | **30 / 32** (29 with CS tied low) → 2 spare (3) |

Spares are test pads by default; one can become the dock **accessory-ID** ADC (resistor
value → accessory type) if you want iAP dock compatibility.

**Expander (TCA9535, 16-bit, 3 free):** 5 buttons · hold switch · headphone plug detect ·
charger `CHG_STAT` · charger `PG` · **USB VBUS sense** · `BT_PWR_EN` · `BT_RST`.

---

## 7. Hardware design notes

**Power.** 30-pin 5 V → TVS/ESD → BQ24074-class charger (1 A, NTC) → protected Li-po
(1 000–1 500 mAh) → TPS62840-class buck (3V3, 500 mA) → rails. MAX17048 gauge on I²C.
Load switches: wheel, LCD/backlight. TVS on dock 19/20 even though unconnected.

**Current (3.7 V).** Decode 60–80 mA + LCD/backlight ~60 mA + codec ~10 mA + SD bursts
~30 mA ≈ **150–170 mA playing**. In the **4G** cavity a 2 000–2 500 mAh cell fits →
**12–16 h**; the 5G's 11 mm allows 1 000–1 500 mAh → 6–10 h. Idle/light sleep 1–3 mA →
weeks. Wi-Fi is +120 mA average and, inside a **stainless-steel back**, will be poor to
useless — treat it as a desk/sync-only radio (off by default).

**Thermal.** S3 at 240 MHz + backlight ≈ 1 W. Metal back is a feature: thermal pad from
the module shield to the case. Keep the charger away from the battery NTC.

**Thickness.** bezel → gasket → panel (≤2 mm) → carrier → board → battery. Verify total
depth before layout; a panel module with a PCB backplate is the most common way this
design fails.

**Serviceability.** FPC connectors, test pads (3V3/GND/UART/USB), 30-pin for USB and
charging, 2-pin pogo/UART pad for rescue flashing, spares of every stock flex.

**ESD.** TVS on jack/dock/USB; series resistors on I²C, SPI and wheel lines; wheel runs
at 3V3 so no level shifting.

### 7.1 The bottom edge: dock, USB-C, microSD — what fits

The 5G is **103.5 × 61.8 × 11 mm**, and its **headphone jack is on the top-right edge**,
next to the hold switch — not on the bottom. (That is a 5G/4G difference worth checking: on
the 4G the jack sits on the bottom **via the separate jack board**, which is also where its
wheel switches were decoded; on the 5G the jack moved to the top and the switches moved back
to the mainboard through the wheel flex. **[verify]** on the 4G/3G variants.)

So the **5G's** bottom end cap is a 61.8 × 11 mm plastic face whose only feature is the 30-pin
(~21.5 mm, centred) — ~40 mm of width empty. The **4G's** is 61 × **14.5** mm and busier: the
30-pin **and the jack opening** (the stock jack board sits at the bottom on a 4G). Dock (21.5) +
jack (6) + USB-C (9) + card slit (12) + walls ≈ 53 mm of 61 — **it still fits**, with less slack
than the 5G.

| Footprint | Size | 
|---|---|
| USB-C receptacle | 9.0 × 7.35 × 3.3 mm (opening ~9.0 × 3.3 mm) |
| microSD push-push socket | ~13.5 × 14 × 1.5 mm (card 11 × 15 × 1 mm, needs ~1–2 mm of ejection travel) |
| 30-pin (if kept) | ~21.5 mm wide |

**DECIDED: no 30-pin on the board.** USB-C + card slit in the printed bezel, both in the space
the dock used to occupy, plus a **6-pad pogo strip** that keeps line-out and dock control alive.
The stock 30-pin bezel and the donor board stay in the bag, so the case is untouched.

With the dock gone the 4G bezel is comfortable, not tight: jack 6 + USB-C 9 + card slit 12 +
pogo strip 13 + walls ≈ 46 mm of 61 mm.

| Option | Bottom edge | Keeps dock / line-out / iAP | Status |
|---|---|---|---|
| **USB-C + µSD + pogo** | ~46 mm of 61 | via the pogo strip only | **chosen** |
| 30-pin on the board | 21.5 mm, plus everything else | native | rejected: not in JLC stock (hand-solder ~30 pads), and a third of the edge |
| 30-pin **and** USB-C | ~56 mm | native | rejected: two large connectors, extra area, 12 V hazard, more failure points |

**Why, in one table** — the choice was constrained by assembly more than by taste:

| | 30-pin on the board | USB-C only (printed bezel) |
|---|---|---|
| Sourcing | **not in JLC stock** → JLC ships the board without it, and you hand-solder ~30 pads (or harvest it from the donor board) | in stock, machine-placed |
| Bottom edge | 21.5 mm of 61 | 9 mm |
| Dock / line-out / iAP | **native** | lost, unless restored via pogo pads |
| 12 V FireWire pins | present, must be TVS'd and left unconnected | gone |
| Mechanical | large solder joints, the stock weak point | modern, small |
| Cables | any 30-pin cable or dock already owned | any USB-C cable |

**Consequences, so nobody re-litigates them:**

- **One charge input** (USB-C VBUS). No ideal-diode OR-ing, no second path. 5.1 kΩ CC
  pull-downs request up to 3 A at 5 V; the charger is still current-limited to ~1 A by the cell.
- **No 12 V anywhere near the bottom edge**, and no 30-pin solder joints to be the mechanical
  weak point. The harvested-connector sourcing problem disappears with it.
- **Line-out and iAP move to the pogo strip**: six ENIG pads — `L · R · GND · iAP_TX · iAP_RX ·
  3V3` — on the bottom edge, exposed through a ~13 × 3 mm window in the printed bezel, with ESD
  diodes and a resettable fuse on the 3V3 pad. A printed dock base with spring pins (or a short
  adapter cable) restores dock line-out and control; the mapping to the dock's original contacts
  is in `docs/hardware-notes.md` §3.
- **Pogo pads are a hedge, not a promise**: if that dock base never gets built, old 30-pin docks
  are dead. Say so in the README rather than implying compatibility.
- **USB-C does not make transfers faster** — the S3's device PHY is full-speed 12 Mbit/s (§9.4).
  It buys cable convenience and charge rate; the card slot remains the fast path.

### 7.2 The printed bottom bezel

A 3D printer is the right tool here, because the bezel is a **separate part** — the case
itself never gets cut. Practical spec:

| Item | Guidance |
|---|---|
| Material | **PETG** or **ASA** for the final part (handled, UV, warm car). PLA only for fit tests — it creeps. Resin/SLA if you want the fine card slit and a moulded look. |
| Layer orientation | print so **layer lines run across, not along**, the clip tabs — FDM clips break along layer lines |
| Tolerances | apertures **+0.2 mm**; USB-C opening ~9.2 × 3.5 mm with a 0.3 mm chamfer; card slit ~12.5 × 1.4 mm |
| Card mechanics | the slit must **butt against the socket face** (any gap and the card cannot engage), and leave **1–2 mm of room for the card to pop out** — a push-push socket that ejects into a wall is useless. Add a fingernail notch. |
| Connector alignment | design the bezel **after** the PCB layout, or make the port opening a separate **snap-in insert** — then a 0.5 mm PCB shift costs a 10-minute reprint, not the whole bezel |
| Fit check | print the **port apertures only** as a 10-minute coupon, test with the real connector and a card, then print the body |
| Retention | reuse or re-model the stock clips; otherwise **thin VHB tape**, never cyanoacrylate — the bezel must come off again |
| Finish | vapour-smooth (ABS/ASA) or sand + matte clear coat to match the stock plastic |

The linked Cults3D bezel model
(`cults3d.com/en/3d-model/gadget/ipod-classic-generation-5-and-6-connector-bezel-model-gen-5-gen-6-a1236-a1238`)
is a good **reference for the mounting geometry** — clip features, outer contour, wall
thickness — which is the fiddly part that is hard to measure. Two cautions: check its licence
before publishing a derivative (Cults3D models are commonly personal-use, and this project
wants to be publishable), and re-derive the aperture dimensions from your own measurements
rather than trusting someone else's printer calibration. For a public build, model the bezel
from the mounting geometry you measure and keep the Cults file as a private cross-check.

### Memory headroom — what can actually be increased

Verified against the S3 datasheet and IDF v5.5 Kconfig, because "add more RAM" is the
question this platform generates most often.

| Lever | Gain | Cost |
|---|---|---|
| **ESP32-S3R16V** (chip-down part: 16 MB octal PSRAM in package) | 8 → 16 MB PSRAM | no module exists → bare QFN, **1.8 V VDD_SPI** (so 1.8 V flash), **65 °C ambient** limit (ECC-on raises it to 85 °C at reduced usable size) |
| **Off-package PSRAM** on SPI0/1 (datasheet: the bus supports off-package flash *and* PSRAM) | up to the 32 MB data window | shares the octal bus with flash; 80 MHz signal-integrity work; a layout decision, not a module swap |
| **Reclaim SRAM** (`CONFIG_SPIRAM_RODATA`, `SPIRAM_XIP_FROM_PSRAM`, draw buffers → PSRAM, radios off, ADF/stack trimming) | ~100–250 KB of the *fast* tier | slower const/code access; measure, don't assume |
| **`esp_partition_mmap()` read-only blobs** (ROMs, WADs, fonts in the 16 MB flash) | 0 PSRAM for data that only needs reading | flash budget; read-only (perfect for emulator ROMs) |
| **ESP32-P4 instead** | 768 KB HP SRAM + 16/32 MB PSRAM, USB-HS, RGB/MIPI-DSI, 85 °C | different SoC, no radio, redesign, ecosystem maturity |
| ~~paging / swap~~ | — | **impossible**: no MMU, no swap |
| ~~second PSRAM chip on SPI2~~ | — | **impossible**: only SPI0/1 is memory-mapped |

Where the 8 MB actually goes: LVGL framebuffer 150 KB, cover-art cache 2–4 MB, library
index a few hundred KB, app arenas (NES ~128 KB, DOOM 2–4 MB). **8 MB is not the binding
constraint today** — PSRAM *latency* (~30–40 cycles per cache miss) and internal SRAM
pressure are. Keep hot loops and audio buffers in SRAM, everything else in PSRAM, and the
module stays N16R8. Revisit only if the cover-art cache and a Doom arena collide; the
chip-down R16V decision, if it is ever made, belongs at P3 (layout), not later.

---

## 8. Firmware architecture

ESP-IDF **5.5.3** (pinned by ADF v2.8) · ESP-ADF **v2.8** (`release/v2.x`) · LVGL
**9.6** + `esp_lvgl_port` · `usb_device_uac` (esp-iot-solution) for UAC. Keep ADF behind
your own `player` interface — ADF `master` is v3.0-in-development and incompatible, and
ESP-GMF is its successor.

| Module | Responsibility |
|---|---|
| `bsp/` | board init, pin map, power sequencing (one header, no magic numbers) |
| `display/` | SPI bus + ST7789 + backlight; panel abstraction |
| `input_wheel/` | SCK-edge ISR → 32-bit packet → `(delta, buttons, touched)`; v1 receive-only (CFG1=1), v2 optional command channel |
| `input_keys/` | 5 buttons, hold, jack detect, VBUS via TCA9535; debounce + repeat/accel (start from Rockbox's 96 clicks/rev, deadband 4, repeat 250 ms) |
| `clicker/` | LEDC burst per detent |
| `player/` | `fatfs_stream → mp3/aac/flac_decoder → i2s_stream_writer`; 16–32 KB ringbuffer on core 1; pre-open next track. ADF decodes AAC/MP3/FLAC/Vorbis/Opus/WAV/AMR — **no ALAC, no DRM** |
| `library/` | SD scan → cached index; ID3v2.3/2.4 + MP4 `ilst` + FLAC Vorbis comments; cover art → TJpgDec → LRU cache in PSRAM |
| `ui/` | Now Playing, Main Menu, Music, Settings, Battery/About; wheel indev with acceleration |
| `apps/` | launcher + linker-section app registry + per-app PSRAM arena | app model in `docs/apps.md` |
| `host_api/` | the app-facing vtable (framebuffer, audio, keys, time, scoped storage) — versioned | apps never touch a peripheral |
| `usb/` | MSC + UAC composite (§9) |
| `power/` | charger state, gauge, sleep policy, hold behaviour |
| `settings/` | NVS (volume, EQ, shuffle/repeat, backlight, theme) |

Threading: LVGL on core 0, decoder + I²S on core 1, wheel ISR elsewhere, no PSRAM from
ISRs.

### 8.0 C or Rust? (and does Rust run faster?)

Short answer: **no meaningful performance difference, and the code that would benefit is C
either way.**

| | C (ESP-IDF, Xtensa GCC) | Rust (esp-rs) |
|---|---|---|
| Backend | GCC 13/14 xtensa fork | LLVM (Espressif's Xtensa fork — not upstream LLVM) |
| Speed on the same LX7 | baseline | **±5 %, function by function** — this is GCC-vs-LLVM, not language |
| Binary size | baseline | 10–30 % larger (with `panic=abort`, `opt-level=s`) — irrelevant on 16 MB |
| ESP-ADF (decoders ship as prebuilt xtensa `.a`) | native | **FFI only** — and that is where the audio CPU time goes |
| LVGL | native | bindings over the same C library |
| Emulator cores (nofrendo, PrBoom) | native | FFI |
| LX7 SIMD / `esp-dsp` intrinsics | first-class | thin, immature — **the one place Rust would cost real performance** |
| Memory safety in *our* code (ID3/MP4/FLAC parsers — the actual risk surface) | manual | free |
| Toolchain longevity | Espressif GCC fork | Espressif LLVM fork **plus** esp-idf-svc ↔ IDF ↔ ADF version matching |

The levers that actually move performance on this chip, in order of effect:

1. **`-O2`/`-O3` + LTO**, not the debug level (`CONFIG_COMPILER_OPTIMIZATION_DEBUG`, `-Og`) that
   ESP-IDF starts you on — worth more than any language choice.
2. **Hot loops in IRAM** (`IRAM_ATTR`): flash XIP costs cache misses, PSRAM costs 30–40 cycles each.
3. **DMA + IRAM buffers** for the panel and I²S; never let an audio buffer live in PSRAM.
4. `esp-dsp` / LX7 SIMD for mixing, resampling and JPEG decode.
5. `-ffunction-sections -fdata-sections`, `codegen-units=1`, and no `printf` in hot paths.

**Verdict: C for v1.** The measured work is ADF (C blobs), LVGL (C) and, if ever, emulator cores
(C). Rust would add a second toolchain, a second version-matrix and an FFI seam through ADF's C
callback pipeline, and would make the one hot path we own — the parsers — neither faster nor
slower.

Where Rust *is* worth considering, if you want it for its own sake: a **single Rust component
behind a narrow C API** for the library indexer / tag parsers, host-tested with `cargo test` and
fuzzed. Zero performance risk, a real safety gain on the code that eats untrusted bytes, and no
dependency on the audio or UI stack. Host-side tooling (the sync companion, CI helpers) is a
free choice — Rust there cannot affect the device.

### 8.1 Testability contract

CI runs **before** there is hardware (details and honest limits: `docs/ci.md`). Three
things must therefore be in the first firmware commit, not retrofitted:

1. A **`sim` board variant** (`bsp/boards/sim/`, `sdkconfig.sim`, `CONFIG_BOARD_SIM`):
   the same components and UI, with an ILI9341 panel driver instead of ST7789, keys read
   from plain GPIOs instead of the TCA9535, and a stub codec — because the emulator
   models none of those three parts. Everything else runs for real.
2. **Console markers** behind `CONFIG_TEST_MARKERS` (`BOOT_OK`, `INDEX_OK n=`, `WHEEL_OK
   idx=`, `USB_OK`, `UAC_OK`) so the emulator can assert with `--exit-on`.
3. **A deterministic boot path** — no `esp_random()` or wall-clock dependence in init,
   no unbounded retries. A flaky emulated run gets switched off, and then CI is worth
   nothing.

Tier 0 is a host build of the pure logic with ASan/UBSan: wheel packet decoder (against
replayed P0 captures), ID3v2/MP4 `ilst`/Vorbis parsers with fuzz fixtures, library index
builder, scroll acceleration. Tier 1 adds `lv_snapshot` UI goldens, the two firmware
builds and a RAM/flash size gate. Tier 2 boots the real image in esp32sim with a real FAT
volume, a scripted USB host and a pin-level clickwheel.

The payoff: the wheel is a self-contained SPI master, so replaying its packets is a
faithful test of the whole input path — and USB composite enumeration, the project's other
sharp edge, is testable without a PC.

**Build the LVGL simulator on day one** as well (host build against the SDL driver) —
weeks saved on a 30-second flash cycle, and it is the same code the snapshot tests use.

---

## 9. USB DAC mode (UAC) — v1 scope, locked

**Not** line-out over USB. Line-out is analog; USB carries digital PCM. The iPod
enumerates as a **USB Audio Class device — a soundcard** — and whatever the host plays
comes out the headphone jack and the dock line-out. It is exactly what a $9 USB-C→3.5 mm
dongle does, except: real headphone amp, iPod UI, and your library still on the SD.

Locked decisions:

| Item | Decision |
|---|---|
| Class | UAC 1.0, class-compliant (no drivers), isochronous **feedback endpoint** |
| Format | **48 kHz / 16-bit / 2 ch** fixed at build time (`CONFIG_UAC_SPEAKER_CHANNEL_NUM=2` — the default is 1, mono) |
| Clocking | in UAC mode the I²S clock is pinned to the UAC rate and the local player is paused: one audio path, no mixing, no resampling |
| Codec/amp | **ES8156 at 32 Ω IEMs is a maybe**: its I²C volume register is a real advantage, but its headphone-amp output impedance and noise floor must be measured into the KZ ZSN Pro. **Bake-off in P1 against PCM5102A + a low-Zo amp** (TPA6132A2-class) and pick by numbers: `docs/audio.md` §0 sets < 0.5 Ω and "inaudible hiss" as the deciders |
| UX | on plug-in, modal: “USB: Disk + DAC” / “Charge only”, with a timeout default; mode shown in the status bar |
| Storage | the host owns the FAT volume while enumerated: pause, unmount, remount on eject |
| Acceptance | P1 gate — Windows 10/11, macOS, Linux (PipeWire), Android, USB-C iPhone |

### 9.1 Signal path

```
host (PC / Mac / Android / USB-C iPhone / console)
   └─ USB isochronous OUT, 48 kHz 16-bit stereo
        └─ usb_device_uac (TinyUSB) → ring buffer (10 ms)
             └─ I²S TX → ES8156 → HP amp → 3.5 mm jack + dock line-out
```

- **Clock mismatch is handled for you.** USB audio is asynchronous to the codec's I²S
  clock; `usb_device_uac` implements the **isochronous feedback endpoint** (it reports
  consumption based on FIFO fill), so you do not write a resampler. Lost packets →
  silence, not a pitch shift.
- **Volume/mute** from the host's slider maps onto the codec's I²C volume, so the two
  stay in sync; mirror the value in the iPod UI.
- **Rate is fixed at build time** (`CONFIG_UAC_SAMPLE_RATE`, default 48000). Hosts
  resample transparently. Set `CONFIG_UAC_SPEAKER_CHANNEL_NUM=2` — it defaults to **1**
  (mono), which will confuse you for an hour.
- **Latency** ~10–30 ms: fine for music, wrong for games/AV sync. Say so in the README.

### 9.2 Composite with mass storage

`CONFIG_USB_DEVICE_UAC_AS_PART` exists precisely for this: you supply your own TinyUSB
descriptors and the UAC interface numbers, so one plug gives the host **a disk and a
soundcard simultaneously** — drag FLACs onto the iPod while the PC's Spotify plays
through it. Use `tusb_composite_msc_serialdevice` as the descriptor skeleton.

Caveats to design around:
- UAC1 has a documented **Windows-vs-Linux descriptor incompatibility** in this
  component (and `UAC_SUPPORT_MACOS` for macOS). Pick your host matrix and test all
  three early; this is the one part of the firmware that can be blocked by something
  outside your control.
- S3 USB is **full-speed (12 Mbit/s)** — the same class as the original iPods (12 Mbit/s,
  with FireWire 400 as the fast path we can't have). 48 kHz/16-bit stereo is 1.54 Mbit/s
  (~13 % of the bus): comfortable, but no 96 k/24-bit. **MSC tops out near 1 MB/s**, so a
  30 GB library over USB is hours — bulk loading is "eject the card", or Wi-Fi, not USB.
- Share the SD carefully: MSC writes while the player has the FS mounted. Plan
  "host owns the FS while enumerated" (pause playback, unmount, remount on eject).

### 9.4 Getting music onto it: the transfer math

"USB is 12 Mbit/s" is the whole story for one path and only the first sentence for the
others. Measured-class figures, with the arithmetic shown so it can be re-done:

| Path | Link ceiling | Realistic sustained | 8 GB | 30 GB |
|---|---|---|---|---|
| **SD card out** (card reader) | UHS-I, 40–90 MB/s | **30–80 MB/s** | ~2–4 min | ~7–15 min |
| **Wi-Fi** 802.11n 1T1R, clean channel | 150 Mbit/s PHY (40 MHz) | 2–4 MB/s raw TCP; **1–3 MB/s** through HTTP + FatFS; 0.5–1.5 MB/s with the case closed | 45–90 min | 3–7 h |
| **USB MSC** (S3 is full-speed) | **12 Mbit/s = 1.5 MB/s** (silicon limit) | **0.8–1.1 MB/s** | ~2.2 h | ~8 h |
| **BLE 5** GATT (2M PHY, MTU 247) | 2 Mbit/s PHY | **20–100 kB/s** | 22–110 h | ~4–17 days |

What that means:

- **USB's ceiling is silicon, not our design**: the S3 has no high-speed USB, so 1.5 MB/s is
  the theoretical maximum and ~1 MB/s is what MSC actually does. There is no firmware trick
  that fixes this.
- **Wi-Fi is 1–3× USB, not 10×.** The PHY promises much more, but the bottleneck moves to the
  TCP stack, the HTTP server and FatFS writes on a busy core — and then the aluminium case
  and a small antenna take another bite. It is a **convenience** win (no cable, incremental
  background sync, no PC-side app), not a speed win.
- **BLE is a control plane, not a file pipe.** 20–100 kB/s means hours per album. Use it for
  AVRCP-style metadata/transport from a phone, if ever — never for library transfer.
- **The fast path is the card itself**, by an order of magnitude. Which is why the microSD
  must be reachable without opening the case (`docs/audio.md` §11, risk 12c) — that decision
  buys 30× more transfer speed than any radio.
- USB and Wi-Fi are close enough that the choice is about **friction, not bandwidth**: one
  album (350 MB FLAC) is 6 min over USB, 2–4 min over Wi-Fi. A delta-sync companion tool
  makes ~1 MB/s perfectly liveable; copying a whole library does not.

### 9.5 Is there a cheap IC that makes USB-C more useful?

Mostly no — with one exception that is genuinely interesting. Sorted by what people usually
mean by "more useful":

| Want | Part | ~Cost | Verdict |
|---|---|---|---|
| **Fast sync over the cable** | **Microchip USB2244** (USB 2.0 Hi-Speed SD/MMC flash media controller) + a load switch to power-gate it | **$2.5–4** (+ ~36-pad QFN, ~8 passives) | **the only real win.** The S3 is stuck at 12 Mbit/s; this IC makes the *card* appear to the PC at Hi-Speed — 30–40 MB/s read, ~20 MB/s write, i.e. **30 GB in ~20–30 min instead of ~8 h** |
| Faster charging (PD) | HUSB238 / CH224K sink | ~$0.40 | **no.** 5 V/3 A is already 15 W; a 1 000–1 500 mAh cell wants ~1–1.5 A (≤6 W). Charging is **cell-limited, not port-limited** |
| Being a USB host (read a stick, keyboard) | 5 V boost + CC/ID handling on a GPIO | ~$0.80 | niche; the firmware (MSC host + FAT + UI) costs far more than the parts. Not for v1 |
| More device classes | **none** | $0 | already free: MSC + UAC + CDC + HID composite is firmware work, not silicon |
| USB-C at all | 2 × 5.1 kΩ CC pull-downs + ESD array | ~$0.20 | mandatory, and the whole reason the port works |

**How the USB2244 route works** (and why the card slot makes it optional):

- The reader IC is a self-contained USB MSC device that drives the SD card itself. So the card
  has two possible hosts: the S3 (SDMMC) and the reader (when a PC is on the bus).
- No mux is strictly needed: hold the reader **off** (load switch) while on battery, and when
  VBUS + enumeration appears, the S3 unmounts its filesystem, deinits the SDMMC host, releases
  the bus, then powers the reader. On unplug, reverse. A 6-channel SPDT (TS3A27518E-class) is
  the belt-and-braces version if you want guaranteed bus isolation.
- That handshake is the **risk**: get it wrong and a sync corrupts the card. It is a
  firmware-discipline problem, not a hard one, but it is more fragile than "the card is in
  your hand".
- **It wins where a slot cannot fit.** On a 5G the printed bezel gives you a slot cheaply, so
  the reader is convenience. On a **4G/3G variant** — bottom edge already occupied by the jack
  board — the reader IC is what lets a sealed device still sync at speed.

**Verdict:** add it only if you decide against an accessible card slot (or for the cramped
generations). If the bezel slot exists, $3 + a QFN + a handshake buys convenience, not
capability, and the $0 path is right there.

The real "more useful" upgrades are free: a **composite** device (mass storage + soundcard +
CDC console + HID media keys), **UF2/DFU recovery** so a bricked device is a drag-and-drop, and
bus-powered operation with a dead cell.

Recommendation: **SD card as the primary path, USB MSC as the always-works path, Wi-Fi as an
opt-in "sync mode"** (start an AP for a few minutes, no internet, no cloud, off otherwise) —
which also keeps the distraction-free promise intact.
- No new hardware: same two USB pins (19/20, already on the dock). Add only a **VBUS
  sense** — one expander pin, which is why the expander is 16-bit (§5).

### 9.3 Why it is a good fit here

- It is the natural replacement for the Bluetooth you dropped: a **USB-C iPhone or
  Android phone streams straight into the iPod** — wired, no RF, no codec, no second MCU.
- It makes the dock connector you are already keeping genuinely useful: iPod on the
  desk = charger + soundcard + line-out to a stereo.
- Optional bonus if you use the **ES8388** (it has an ADC) and the dock **line-in pins
  5/6**: expose a UAC *input* too, so the iPod can record to SD or act as a USB capture
  device. `usb_device_uac` supports mic channels; costs nothing but 2 small caps.

---

## 10. Phases

| Phase | Work | Exit criteria | Est. |
|---|---|---|---|
| **P0 Discovery** | **4G donor** teardown; measure the window opening (must clear **40.8 mm**), cavity, stack height, jack-board flex pinout; capture wheel packets **including the button byte**; order 3 candidate **2.0"** ST7789 IPS panels; decode the wheel on a bench MCU; record real gestures as CI fixtures | Window clears the panel; stack budget holds; wheel + buttons decode from a real capture; `fixtures/wheel/*.hex` replay green on the host | 2–3 wk |
| **P1 Bench prototype** | DevKitC-1 + breakouts: 4G wheel packet decoder (buttons included), ST7789 over SPI at 40/80 MHz, LVGL UI skeleton, ADF playback from SD, **codec bake-off — PCM5102A breakout (already on hand) + an amp board vs ES8156 — into the KZ IEMs**, MSC+UAC composite | Menu scrolls **at 60 fps with wheel→pixel < 50 ms p95** (`docs/ui.md` §2); 1 h uninterrupted playback; UAC plays from all three hosts while the disk mounts; **§7 silence test passes and §8 numbers are recorded, with the codec choice justified by them**; per-rail current; CI tiers 0–2 green | 6–8 wk |
| **P2 Panel + mechanical** | Printed carrier + gasket, panel behind the real window, backlight current, alignment, light leakage | Front half looks stock from 30 cm | 2–3 wk |
| **P3 PCB rev A** | Schematic, 4-layer 0.8 mm layout, order 5, assemble 3 | Boots; panel/SD/codec/wheel/expander enumerate | 5–7 wk |
| **P4 Firmware v1** | Library index, metadata + cover art, **theme system + 3 built-in themes**, **playlists (M3U8) + favourites**, full UI, settings, UAC mode switching + storage handoff, power/sleep, haptics + optional clicker, launcher + app ABI | 50 GB library browses < 1 s; 10 h playback on 1 500 mAh; 100 sleep/wake; 20 hot-plugs; UAC survives unplug/replug mid-stream | 8–11 wk |
| **P5 UX + measurement** | Silent-mode UX (screen off while playing, wheel = volume, unplug → pause), gapless + ReplayGain, resume-position journal, thermal soak, standby; **re-run the whole §8 suite on the assembled unit** | Silent test passes with the case closed; §8 numbers within target; standby < 3 mA; case < 45 °C charging; resume < 300 ms | 4–5 wk |

Elapsed part-time for one person: **5.5–7.5 months** (P1 grew: the UAC test matrix is now
a gate, not a nice-to-have). Critical path: P0 (stack height + panel sourcing) → P3.
P2 overlaps P3; P1's UI work can start on the simulator before the panel arrives.

**Milestone 0 shopping list:** donor 5G ×2 (+1 for spares) · ESP32-S3-DevKitC-1 N16R8 ·
3× candidate 2.4" 240×320 IPS ST7789 panels (bare FPC) · **ES8156 breakout** (plus an
ES8388 for comparison) · microSD breakout · 8-pin FPC breakout for the wheel · logic
analyser ≥ 8 ch · bench PSU with mA readout · USB power meter · sacrificial 30-pin cable
· spare jack/wheel flexes · **audio measurement rig**: USB interface, 32/300 Ω loads, REW
(`docs/audio.md` §9).

---

## 11. Risks

| # | Risk | Sev | Mitigation |
|---|---|---|---|
| 1 | Panel doesn't fit the stack / window | high | bare FPC panel ≤2 mm; measure + print carrier in P0/P2 before layout; 3 candidates |
| 2 | **UAC descriptor matrix** (Windows vs Linux vs macOS) blocks the feature | med-high | it is now a **P1 gate**: test all five hosts on dev boards before layout; `UAC_SUPPORT_MACOS`; if one host refuses the composite, ship it behind a per-host flag |
| 3 | SPI is too slow for the fancy UI | med | partial refresh + band updates; skip or 30 fps-limit Cover Flow; validate at 80 MHz in P1 |
| 4 | Panel EOL / batch changes FPC pinout | med | buy 3+ one batch; documented pinout; second source |
| 5 | 30/32 pins leave little margin for "one more feature" | med | tie LCD CS low (3 spare); 1-bit SD (6 spare); expander has 3 free bits; BT is already reserved |
| 6 | Charger + amp + backlight thermal load in a sealed case | med | thermal pad to metal back; charge-current limit while playing; NTC; soak test |
| 7 | Wheel command channel (MISO must shift on the wheel's clock) | med | v1 receive-only; add only if standby current demands it |
| 8 | 15-year-old flexes/connectors | med | spares; FPC connectors; continuity test |
| 9 | ADF is maintenance-mode; no ALAC/DRM | med | pin ADF v2.8 + IDF 5.5.3; `player/` behind an interface; document the codec gap |
| 10 | ~~Dock 12 V on pins 19/20~~ — **moot**, no 30-pin is fitted | — | resolved by the §7.1 decision |
| 10b | Old 30-pin docks only work through a printed pogo base that may never be built | low-med | say so in the README; the 3.5 mm jack and USB-C cover the common cases |
| 11 | GPL contamination from Rockbox tables | low-med | re-derive init sequences from datasheets |
| 11b | **Emulator ports are GPLv2** (PrBoom; nofrendo despite an Apache header) — linking them makes the firmware GPLv2 | med | accept it (personal, source-available project) or keep emulators as separate images (app model B) with their own licence |
| 12aa | **It feels slow or hisses** — the stated abandonment criterion, measured against a phone + BT earbuds | high | latency budgets (`docs/ui.md` §2) and the IEM silence test (`docs/audio.md` §0/§7) are **P1 gates**; if the SPI panel cannot hit 60 fps scrolling, revisit the interface before layout |
| 12a | **SPI display noise couples into the audio chain** — the classic DIY-player defect | high | analog block on the opposite edge, series R on SPI, guard traces; the §7 silence test is a **P1 gate**, not a P5 check |
| 12b | Quality is unverifiable without a rig, so "sounds fine" ships | med | buy the ~$200 rig before P1; commit the §8 numbers per build |
| 12c | **Getting music onto it is painful** — microSD only reachable by opening the case, USB ≈ 1 MB/s (silicon) and Wi-Fi only 1–3× that | high | printed bottom-cap SD slot = 30× faster than any radio (§9.4); Wi-Fi only as opt-in sync mode |
| 12 | An app starves the player's memory or takes the audio device | med | declared `ram_kb` arena checked before launch; audio is exclusive and released on `leave`; size-budget delta per app |
| 13 | No MMU: a bad app panics the whole device | med | NVS "app was running" flag → launcher reports the crash; safe mode on boot; TWDT |
| 14 | **Green CI mistaken for working hardware** — emulation proves logic, not volts | med | `docs/ci.md` states the boundary; audio/power/panel acceptance stays a P1 bench gate; HIL (`pytest-embedded`) once a board exists |
| 15 | Emulated scenarios go flaky and get disabled | med | markers + deterministic boot + fixed fixtures; the harness asserts on emulated time, not wall clock |

---

## 12. BOM sketch (qty 5, USD, JLCPCB-class)

| Part | ~Unit |
|---|---|
| ESP32-S3-WROOM-1-N16R8 | 4.50 |
| **2.0"** 240×320 IPS ST7789 panel (bare FPC) — 4G; 2.4" for the 5G variant | 6–10 |
| ERM coin motor + N-MOSFET | 0.80 |
| TPA6132A2-class HP amp (only if the PCM5102A path wins the P1 bake-off) | 1.20 |
| 30-pin receptacle — **sourcing risk**: not in JLC stock; harvest from a dead mainboard or buy a repair part | 0–3 |
| ES8156 codec (stereo DAC + HP amp) | 1.50 |
| microSD socket + ESD | 0.80 |
| BQ24074 + TPS62840 + MAX17048 | 3.80 |
| TCA9535 (16-bit exp) + 2 load switches + passives | 1.55 |
| FPC connectors (panel, jack, hold, battery) | 1.10 |
| Backlight driver (only if the panel is a series string) | 0.40 |
| 10-pin 1.27 mm BT footprint (DNP) | 0.05 |
| 4-layer 0.8 mm PCB (5 pcs, amortised) | 8.00 |
| **Per unit** | **≈ 28–33** + donor iPod |

---

## 13. Open questions

1. **4G window fit:** does the front-panel aperture clear a 40.8 × 30.6 mm active area with a
   masking border? If not: 1.8" panel with a printed bezel insert, or a 2.0" part with a smaller
   active area. Measure first — this is the one thing that can invalidate the panel choice.
2. ~~30-pin on the new board~~ **decided: USB-C only + pogo strip** (§7.1). Open detail: pogo
   window placement (beside the USB-C vs under the card slit) and 1 × 6 vs 2 × 3 pads — settled
   at P0 against the real bezel.
3. **Amp board for the bake-off:** you have a PCM5102A module; the missing half is a low-Zo
   headphone amp (TPA6132A2/OPA1622 breakout, ~$8). Order one, or test the DAC into a known-good
   amp you already own?

---

## References

- `docs/hardware-notes.md` — clickwheel protocol, dock pinout, per-generation facts, panel reference
- Clickwheel reverse engineering: https://github.com/Gigahawk/clickwheel_reverse_eng
- Prior art (4G wheel + LVGL + 2" SPI panel, Pi): https://github.com/FaulknerMassimo/rPod
- Rockbox target sources (GPLv2 — read, don't copy): `firmware/target/arm/ipod/{button-clickwheel.c,lcd-gray.c,video/lcd-video.c}`
- ESP-ADF codecs (AAC/MP3/FLAC/Vorbis/Opus/WAV/AMR): `docs/en/api-reference/codecs/`
- UAC device: `espressif/usb_device_uac` (esp-iot-solution) — feedback endpoint, composite via `USB_DEVICE_UAC_AS_PART`
- App model and the Snail OS comparison: `docs/apps.md` · https://snailos.org/dev/compiled
- **UI, theming, latency budgets and haptics: `docs/ui.md`**
- **Audio quality and the UX contract — the primary objectives: `docs/audio.md`**
