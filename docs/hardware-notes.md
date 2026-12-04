# Hardware reference — iPod 3G/4G/5G for a custom mainboard

All facts below are sourced and tagged. Anything marked **[verify]** was not confirmed
from a primary source and should be measured on a donor unit before it goes into a schematic.

## 0. Spec comparison: what the original was, and what replaces it

Sources: Rockbox target headers (`firmware/export/config/ipod4g.h`, `ipodcolor.h`,
`ipodvideo.h` — all GPLv2, facts only), Espressif datasheets. Values marked
**[verify]** are documented but not confirmed from a primary source here.

| | iPod 4G mono (2004) | 4G color / Photo | 5G Video (target) | ESP32-S3-WROOM-1-**N16R8** |
|---|---|---|---|---|
| SoC | **PortalPlayer PP5020**, 2× ARM7TDMI | same | PP5021 + BCM2724 (video) | **2× Xtensa LX7 @ 240 MHz** + 128-bit SIMD + FPU |
| Clock | 80 MHz max (Rockbox PLL setting; often quoted 75–80), 24 MHz idle | same | same family | 240 MHz (datasheet: 1 329.92 CoreMark @ 2×240 MHz), DFS down to 80/40 |
| Integer throughput | 2× ARM7TDMI ~80 MHz, ≈0.93 CoreMark/MHz → **≈149 CoreMark** (estimate) | same | same | **1 329.92 CoreMark** (datasheet, 2 cores @240 MHz) → **≈9×** |
| RAM | 32 MB SDRAM, flat | 32 MB **[verify]** | 32 MB / 64 MB (GB size) **[verify]** | **512 KB SRAM** (≈300 KB free heap after IDF+LVGL) + **8 MB octal PSRAM** |
| Storage | 20/40 GB 1.8" HDD (ATA) | 20–60 GB HDD | 30–80 GB HDD | **microSD, SDMMC 4-bit** (32–512 GB) |
| Display | 2" **160×128, 4 greys** (2 bpp), 102 dpi, HD66753, transflective | 2" 220×176, 16 bpp, 141 dpi, transflective | 2.5" **320×240**, 16 bpp, 160 dpi, behind BCM2724 | 2.4" 240×320 (→320×240), 16 bpp, **167 dpi**, IPS, SPI |
| Audio codec | **Wolfson WM8975** | WM8975 | Wolfson WM8758 | ES8388 (stereo DAC + ADC + HP amp) |
| PMU / RTC | PCF50605 | PCF50605 | — | BQ24074 + MAX17048 + S3 RTC |
| Battery | **630 mAh** default (Rockbox); Apple claim ≈12 h | ~700 mAh **[verify]** | 400–650 mAh **[verify]** | 1 000–1 500 mAh (planned) |
| Draw | ~50–60 mA average (Apple's 12 h), ~100 mA with backlight (Rockbox estimate) | similar | similar | **150–170 mA playing** |
| USB | USB 2.0 **full-speed 12 Mbit/s**, plus **FireWire 400** | same | USB 2.0 FS 12 Mbit/s, FW dropped | USB 2.0 **FS 12 Mbit/s** (device) |
| Radios | none | none | none | Wi-Fi b/g/n + BLE 5 (unused in v1) |
| App model | Pixo OS, fixed feature set | + photo/TV out | + video | LVGL + linker-section apps (`docs/apps.md`) |

What the comparison actually means:

- **Compute: ~7× on paper.** That is the whole reason an NES/DOOM app is plausible here and
  was not on the original. It is also less headroom than it sounds once LVGL and an MP3
  decoder share the cores — hence the size gate and the "apps get an arena" rule.
- **RAM is the one place 2004 wins outright.** 32 MB of *uniform, fast* SDRAM versus 512 KB
  of SRAM plus 8 MB of cache-backed PSRAM. Large working sets (Doom's zone, NES ROMs) must
  live in PSRAM and be streamed with care; small hot data must stay in SRAM. That is a
  design constraint the original never had.
- **Power: ~2.5–3× the draw for ~7× the compute.** Consequence: similar-to-worse runtime
  than the original (`6–10 h` on 1 000–1 500 mAh vs Apple's 12 h on 630 mAh), and the
  original had no thermal budget to speak of — ours does (§7 of the plan).
- **USB is in the same class as 2004** (12 Mbit/s), and the 4G's FireWire 400 fast path is
  gone. So bulk library management is *not* a USB story: pull the card, or use Wi-Fi.
  Same reason it was slow in 2004.
- **Display: 4× the pixels, 16 384× the colours, 1.6× the dpi.** The single biggest visible
  upgrade, and the reason LVGL is worth the flash.
- **Audio is a wash on paper** — both codecs are far beyond audibility — but the iPod's
  reputation came from *system* design (layout, ground, headphone amp), which is now our
  problem rather than a solved one.

---

## 1. Click wheel (3G excluded)

Primary source: **Gigahawk, `clickwheel_reverse_eng`** (captures taken on a 4th-gen
iPod Photo at the flex between mainboard and headphone board), cross-checked against
**Jason Garr's 2010 hack** (AVR driver + captures, 1st-gen/4G-era part).

### 1.1 Connector (4th gen, 8-pin, order printed on the FPC)

| Pin | Signal | Direction | Notes |
|---|---|---|---|
| 1 | VBat | power in | Works from 3.7 V Li-po **and from 3.3 V** (tested) — power it at 3.3 V to avoid level shifting |
| 2 | SCK | wheel → CPU | Push-pull; **hi-Z when idle**. The iPod pulls this line high |
| 3 | CFG1 | CPU → wheel | 0 = command mode, 1 = event-only mode |
| 4 | BTN1 | wheel → CPU | Idle low; ~29.8 ms pulse when center **or** menu is pressed; used to cold-boot the iPod. Good wake source |
| 5 | ? | wheel → CPU | Always low, even with a 10 k pull-up; condition unknown |
| 6 | MOSI | wheel → CPU | **Open drain** — needs a pull-up (100 k used in the wild) |
| 7 | MISO | CPU → wheel | Commands to the wheel |
| 8 | GND | — | |

**5th gen differs:** the click switches are no longer decoded on the headphone board;
there are **extra pins on the touch flex** so the wheel-driving MCU can read them
directly. Expect ~8 protocol pins + up to 6 switch lines. **[verify]** with a
multimeter on the flex: check for a 2×3 matrix vs. five discrete-to-GND contacts.

**4th gen wiring topology:** the wheel flex mates with the **headphone/jack board**,
which carries the jack, plug detect, the 4th (remote) contact, the clicker piezo, and
an 8-pin flex to the mainboard. Reusing the stock jack board is the cheapest path to
"looks and feels stock" — your PCB just needs to matching its 8-pin connector.

### 1.2 Physical layer

The wheel is the **SPI master**. With a pull-up on SCK (so it idles high) it behaves
like `CPOL=1, CPHA=0, LSB-first`:

1. Clock idles high (with pull-up). Without a pull-up it idles low and the packet
   starts with a 2.9 µs start pulse.
2. 32 clocks at **≈55 kHz** (≈18 µs per bit → bit-banging/sampling is comfortable;
   the last clock pulse is ~11 µs instead of ~9 µs).
3. Clock returns idle.

Decoder shape: GPIO interrupt on each SCK edge → sample MOSI → 32 bits. With CFG1=1
the wheel streams packets continuously at **~1.465 kHz** (all `0xFF` when idle), i.e.
~47 k edges/s ≈ a few percent CPU. Touch events top out at ~67 Hz, so ≥21 empty
packets separate real events — a cheap validity filter.

### 1.3 Event packet (wheel → CPU)

| Byte | Meaning |
|---|---|
| 0 | Header, always `0x35` |
| 1 | Buttons, 1 = pressed: `? ? Menu Play/Pause Prev Next Center ?` (Menu = 0x20, Play = 0x10, Prev = 0x08, Next = 0x04, Center = 0x02) |
| 2 | Touch position: `0x00` at the top (Menu), +2 per step clockwise, wraps at `0xBE` → **96 positions/revolution** |
| 3 | Touch valid: `0x00` = no finger (ignore position), `0x80` = finger down, position is meaningful |

Button presses can produce garbage position values → ignore position when byte 3 = 0.

### 1.4 Commands (CPU → wheel; requires CFG1 = 0)

Commands are 4 bytes shifted out on MISO **synchronised to the wheel's own clock** —
this is the awkward part: you must drive one bit per wheel clock edge, not clock it
yourself.

| Command | Meaning |
|---|---|
| `95 02 00 C0` | Sleep — wheel then only sends button events, no touch events |
| `1D 01 00 C0` | Sent by the iPod on wake; wheel replies `75 04 02 00` |
| `95 82 00 C0` | Second init command (only if the wheel could send its reply) |

### 1.5 Low-power behaviour (what the original does, worth copying)

- **Power off**: CPU deep sleep, wheel asleep, wakes on the BTN1 pulse (center/menu only).
- **Sleep**: wheel asleep → touch ignored, buttons still reported.
- **Hold**: power to the wheel is cut by a PMOS. On unlock the wheel emits a burst of
  `0xAA` to announce it is ready.

Implication for your design: gate the wheel's 3.3 V with a load switch driven by the
hold switch **and** a GPIO, and keep BTN1 as a wake interrupt. Then you can ignore the
command channel in v1 (CFG1 tied high, receive-only) without losing much.

### 1.6 Sensitivity (Rockbox's tuning, 4G/5G, `button-clickwheel.c`)

96 wheel clicks/rev · deadband 4 (6 on nano) · repeat timeout 250 ms · "wheel untouched"
timeout 150 ms · fast-scroll timeout 250 ms. Start here rather than at "feels right".

---

## 2. Displays

**v0.3 uses a replacement ST7789 panel**, so the stock facts below are reference material: they
matter if you ever want the original glass, and they define what "fits" means
(320×240, ~50 × 37.5 mm active area, thin). Panel selection sheet is in PLAN §4.2.

### 2.1 Replacement panel reference (ST7789, 2.4", SPI)

| Parameter | Stock 5G | Replacement (v0.3) |
|---|---|---|
| Diagonal / aspect | 2.5", 4:3 | 2.4", 4:3 |
| Native orientation | landscape 320×240 | **portrait 240×320** — ST7789V is a 240RGB×320 controller; MADCTL (`swap_xy` + `mirror`) gives landscape 320×240 |
| Active area | ≈ 50 × 37.5 mm **[verify against the window]** | 36.72 × 48.96 mm portrait → **48.96 × 36.72 mm landscape** |
| Dot pitch | — | 0.153 mm |
| Colour | 65 k (RGB565) | 65 k RGB565 (the panel also does 262 k in 18-bit; unused) |
| Interface | unknown (behind BCM2724) | 4-wire SPI, **write-only** (no MISO, no RD) |
| Panel type | TN, transmissive (transflective hint in Rockbox config) | pick **IPS** |
| Backlight | check the stock topology before assuming | check LED topology before buying: parallel LEDs (3.0–3.2 V, ≤80 mA) preferred; a series string needs an on-FPC driver or a 12 V boost |
| Thickness | thin — the stack has almost no margin | bare panel on FPC ≤ ~2.0 mm; a module with a PCB backplate (3–4 mm) will not fit |
| Driver support | — | `esp_lcd_panel_st7789.c` ships in ESP-IDF v5.5 — no driver work |
| Max SPI clock | — | vendor timing is conservative (≈15–20 MHz); modules reliably run 40 MHz, 62.5/80 MHz is common — validate on the bench |

Also in the family, for context: the **Nano 3G** is 2", 240×320 at 204 ppi, 6.5 mm thick,
with a ~280 mAh class cell and its hold switch on the bottom. It does not fit this design —
PLAN §1.1 has the stack arithmetic.

A 2.8" 240×320 panel is 56 × 42 mm — too big for the window (it would need a
custom front bezel). A 2.5" 4:3 panel the size of the stock one exists but is mostly
**RGB** interface, which costs 20 GPIOs and does not fit the budget (PLAN §5).

ST7789 panels often break out a **TE** (tearing-effect) signal for vsync-synced
flushes; nice to have, but it costs the one spare pin.

### 2.2 Stock panels (reference)

| Gen | Panel | Controller | Interface | Drive from ESP32-S3 |
|---|---|---|---|---|
| 3G | 160×128 mono/4-grey STN, 2" | **HD66753** | MPU parallel (Rockbox uses DBOP, 16-bit) | Yes — i80 8-bit + HD66753 init |
| 4G | 160×128 mono, 2" | **HD66753** | same | Yes |
| 4G color / Photo | 220×176 color, 2" | unknown **[verify]** | unknown | Probe |
| **5G / 5.5G** | **320×240 color, 2.5", 65 k** | **none visible — panel is fed by BCM2724** | **unknown** | **Probe first** |

Evidence for 5G: Rockbox's `lcd-video.c` drives the display entirely through
`BCM_DATA` / `BCM_WR_ADDR` / `BCM_CONTROL` (a 16-bit peripheral bus to the BCM2724)
and issues BCM-level commands (`BCMCMD_LCD_UPDATE`, `..._UPDATERECT`, `..._SLEEP`).
The panel's own timing is inside the BCM's firmware, so the panel-side bus has to be
measured, not read out of source. `SOC_LCD_I80_SUPPORTED` and `SOC_LCD_RGB_SUPPORTED`
are both 1 on the S3, so either an 8080 or an RGB panel is drivable in principle —
the question is pin count (16-bit RGB = 20 GPIOs, see PLAN §6) and the init sequence.

Also in Rockbox's config for this target: `LCD_DEPTH 16`, `LCD_PIXELFORMAT RGB565`,
`HAVE_TRANSFLECTIVE_LCD`, backlight brightness range with `CURRENT_NORMAL 24`.

If you ever do probe the stock 5G panel: data-line count; WR/RD/RS/CS/RESET vs
HSYNC/VSYNC/DE/PCLK; panel VDD/VGH/VGL; backlight topology (LED string → boost, or
single LED + resistor) and its drive voltage/current; reset polarity; whether the
panel needs a standby pin. A useful 5G-specific check is whether the BCM drives the
panel continuously (raw RGB, needs a pixel clock from the S3) or per-rectangle
(8080-style, self-contained controller).

---

## 3. 30-pin dock connector

**Not fitted on the new board** — the design replaces it with USB-C + a 6-pad pogo strip
(PLAN §7.1). This table is kept as the reference for two things: wiring a pogo-based dock
adapter, and understanding what a 30-pin cable does when you plug the *original* board back in.

Signals the pogo strip carries, for the adapter: `L` and `R` (dock pins **3/4**), `GND`
(**1/2/15/16**), `iAP_TX`/`iAP_RX` (**12/13**), `3V3` out (**18**). Everything else on the
connector — FireWire power and data, video, line-in, accessory-ID — is deliberately not brought
out.

Source: pinouts.ru (archived) — canonical table for 3G and later iPods, incl. 4G/5G.
Pin 1 = the end nearest the body in that numbering; verify continuity on a sacrificial
cable before layout.

| Pin | Signal | Notes for a custom board |
|---|---|---|
| 1, 2 | GND | Tied together in the iPod |
| 3, 4 | Line Out R / L | Codec output — free dock line-out |
| 5, 6 | Line In R / L | Ignore |
| 7 | ? | — |
| 8 | Video out | Ignore (5G has TV-out via BCM; not recreating) |
| 9, 10 | S-Video C / Y | Ignore |
| 11 | AUDIO_SW | Grounding routes audio to line-out |
| 12, 13 | iAP UART Tx / Rx (TTL) | Apple Accessory Protocol — dock remotes, car adapters |
| 14, 17 | Reserved | — |
| 15, 16 | GND (audio GND / USB GND) | USB return path |
| 18 | 3.3 V out | Accessory power; optional to supply |
| **19, 20** | **FireWire power 12 V** | **Do not connect.** TVS only |
| 21 | Accessory detect | Resistor to GND encodes accessory type (1 k dock, 6.8 k serial, 500 k+, …) → ADC |
| 22, 24, 26 | FireWire data pairs | Ignore |
| 23 | USB 5 V | Charger input |
| 25 | USB D− | S3 USB (19) |
| 27 | USB D+ | S3 USB (20) |

Charge/negotiation gotchas from the same source: a 5G will only charge from an
unknown 5 V source if D− is pulled to 5 V through 10 k and D+ to GND through 10 k
(500 mA), or with both pulled to 5 V through 10 k. Plan the D+/D− network
accordingly if you want third-party chargers to work.

---

## 4. Generation differences that affect the board

| | 3G | 4G | 5G |
|---|---|---|---|
| Front input | Touch wheel + **4 buttons above it** (Menu/Prev/Next/Play) + center Select | Click wheel (5 switches) | Click wheel (5 switches) |
| Switch routing | Mainboard | Via headphone/jack board | Wheel flex, extra pins |
| Display | 160×128 mono | 160×128 mono / 220×176 color | 320×240 color |
| SoC | PP5002 | PP5020 | PP5021 + BCM2724 |
| Charging | **FireWire 12 V** (and USB) | USB 5 V | USB 5 V |
| Headphone jack | top **[verify]** | **bottom**, via the separate jack board | **top-right**, beside the hold switch |
| Battery | ~630 mAh **[verify]** | ~750 mAh **[verify]** | ~650 mAh (30 GB) / ~850 mAh (60/80 GB) **[verify]** |
| Notable | — | — | Composite TV out, video decode in BCM |

Jack position and switch routing are **linked**, which matters when laying out a variant's
edge zone: on the **4G** the switches were decoded on the bottom jack board (the clickwheel
flex mates with it — that is the 8-pin flex Gigahawk captured), while on the **5G** the jack
moved to the top edge and the switches moved back to the mainboard through extra pins on the
touch flex. Same protocol, different physical routing. Consequence for this project: the
**5G's bottom edge holds nothing but the dock connector**, so a printed bezel there has
~40 mm of free width (PLAN §7.1) — a 4G variant would not be so lucky.

3G is a different product mechanically (four separate buttons, FireWire charging) —
don't try to make one PCB fit it.

---

## 5. Clicker (the click sound)

On the headphone/jack board (confirmed on 4G, **[verify]** on 5G), **AC-coupled by a
capacitor**, driven by a GPIO square wave (the original is louder than a bare 3.3 V GPIO — a low-Rds(on) MOSFET on
the 3.3 V rail reproduces it almost exactly; a P-channel is the sane choice because the
clicker references digital GND). Reproducing the waveform is enough; it is a
per-detent burst, not a tone. Cheap authenticity win — do it in v1.

---

## 6. Source map for further digging

| What | Where | Licence |
|---|---|---|
| Clickwheel protocol, captures | github.com/Gigahawk/clickwheel_reverse_eng (+ `clickwheel_breakout_4th_gen` KiCad) | docs only |
| Clickwheel AVR driver, original writeup | jasongarr.wordpress.com/project-pages/ipod-clickwheel-hack/ | non-commercial |
| 4G wheel + LVGL + 2" panel prior art | github.com/FaulknerMassimo/rPod | check repo |
| 5G LCD/BCM driver | Rockbox `firmware/target/arm/ipod/video/lcd-video.c`, `lcd-as-video.S` | **GPLv2** |
| 5G/4G button + wheel logic | Rockbox `firmware/target/arm/ipod/button-clickwheel.c` | **GPLv2** |
| Mono panel (HD66753) driver | Rockbox `firmware/target/arm/ipod/lcd-gray.c` | **GPLv2** |
| Power/battery/ADC | Rockbox `power-ipod.c`, `adc-ipod-pcf.c`, `powermgmt-ipod-pcf.c` | **GPLv2** |
| Dock pinout | pinouts.ru/PortableDevices/ipod_pinout.shtml (archived) | — |
| ESP32 A2DP sink/source, AVRCP, LE Audio | github.com/espressif/esp-gmf → `packages/esp_bt_audio` | Apache-2.0 |
| ESP32 A2DP source example (ESP32 only, not S3) | ESP-IDF `examples/bluetooth/bluedroid/classic_bt/a2dp_source` | Apache-2.0 |

Treat Rockbox as a **reference to read, not code to copy** unless you're willing to make
the firmware GPLv2 — especially the HD66753 and BCM init tables. The clickwheel facts
above came from independent captures, so a from-scratch driver there is clean.
