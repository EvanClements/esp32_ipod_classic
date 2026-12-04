# esp32-ipod

Replacing the internals of a 4th-gen iPod (5G as the thin variant) with an ESP32-S3
mainboard. **The point is a music player**: audio quality and a
distraction-free listening experience are the primary objectives, and giving this
specific family of iPods a second life is the third. Apps, emulators and the USB DAC
are optional extras that must never compromise those.

The object being revived is a 15–20-year-old iPod (**4G first**, then 5G and 3G; the
Nano 3G does not physically fit, see PLAN §1.1), so the modification is designed to be
**reversible**: printed replacement parts instead of cuts, and the original board kept.

The 4G is the right first target: 14.5 mm of depth takes a 2 000–2 500 mAh cell (12–16 h of
playback), the five switches arrive inside the wheel packet (no button GPIOs), and the stock
jack board stays whole.

It reuses the case, hold switch, 3.5 mm jack, click wheel and clicker, with a
**2.0" 240×320 IPS ST7789 panel on SPI** for the 4G window (2.4" for the 5G; the stock
5G panel hides behind a Broadcom BCM2724, so its bus is undocumented). **No Bluetooth is
built** — the S3 has no Bluetooth Classic, so A2DP is impossible on-chip; a 5-GPIO
footprint is reserved for an optional module.

USB does double duty: mass storage **and** a USB Audio soundcard at the same time. The 30-pin
dock connector is **replaced by USB-C** in a printed bezel — old 30-pin docks and accessories
only work again through a pogo-pin adapter base, which is a hedge, not a promise.

- **[docs/audio.md](docs/audio.md)** — the primary objectives: the analog chain, codec
  choice, measured acceptance criteria, and the UX contract (screen off while playing,
  wheel = volume, unplug → pause)
- **[docs/ui.md](docs/ui.md)** — what "feels fast" means in milliseconds, the theme
  system, the Rockbox `.wps` import subset, playlists and haptics
- **[PLAN.md](PLAN.md)** — architecture, pin budget, display trade-off, USB DAC
  details, phases, risks, BOM
- **[docs/hardware-notes.md](docs/hardware-notes.md)** — clickwheel protocol, dock
  pinout, per-generation facts, panel parameter reference
- **[docs/apps.md](docs/apps.md)** *(optional)* — the app model: host-owned hardware, a
  versioned app ABI, and why compiled apps live in the image (as Snail OS found)
- **[docs/ci.md](docs/ci.md)** — how the firmware is tested without hardware:
  host unit tests, LVGL goldens, and the real image booted in esp32sim with a
  simulated SD card, USB host and clickwheel

Stack: ESP-IDF 5.5.3 · ESP-ADF v2.8 (decode/playback) · LVGL 9.6 (UI) ·
`usb_device_uac`. Single MCU, single firmware image, no RF design,
≈ 28–33 USD of parts per unit, plus a ~$200 measurement rig so "audio quality"
means numbers rather than an opinion.

Testing needs no hardware: `python3 ci/run_sim.py --list`.

## History

This repo started in 2021 as *"a revitalization using an iPod Video (5th gen) based off of
the ESP-32 MCU"*, with a phased [TODO.md](TODO.md): play MP3/FLAC → text UI → clickwheel →
Bluetooth A2DP source. Two findings reshaped that roadmap:

- **The ESP32-S3 has no Bluetooth Classic**, so A2DP — source or sink — cannot work on this
  chip at all.
- The **4th-gen case has more room than the 5G** (14.5 mm vs 11 mm), so it became the better
  first target rather than the "variant".

The plan above supersedes `TODO.md`, which is kept for history.
