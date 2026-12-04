# UI, theming, and the "does it feel slow?" bar

The abandonment risk named for this project was **"a slow UI and poor sound"**, with the
explicit baseline: *it has to beat Apple Music + wireless earbuds.* That reframes the UI as a
performance deliverable, not decoration. This document is the contract for that.

(For sound, see `docs/audio.md`.)

---

## 1. What "reinterpretation" means

Not a pixel-for-pixel clone of the 2005 UI, and not a generic touch UI either. Keep the things
that made the iPod legible, drop the things that existed only because of the original hardware:

**Keep**
- One column of text, one selection, no tabs, no drawers, no badges.
- Wheel = scroll, centre = select, Menu = back. The whole app is navigable without looking.
- "Now Playing" is one screen, not a mode.
- Rows are large enough to read at arm's length in the dark (the original was 160×128; we have
  4× the pixels — use them for type size, not for density).

**Drop**
- Scrolling marquees (distracting; use ellipsis + a second line if it does not fit).
- Cover Flow: it is the one feature SPI cannot animate smoothly, and it is a gimmick.
- Nested menus four levels deep. Three levels maximum: Home → list → Now Playing.
- Animations longer than 150 ms.

**Home**
`Now Playing · Music · Playlists · Favourites · Recently added · Settings`
(Music → Songs / Albums / Artists / Genres / Shuffle all.)

---

## 2. Latency budgets (this is the "slow" risk, in numbers)

| Interaction | Budget | Why |
|---|---|---|
| Wheel detent → selection moves on screen | **< 50 ms, p95** | above ~80 ms the wheel feels broken |
| Menu scroll | **60 fps sustained** (16.7 ms/frame) | SPI panel is capable of ~34 fps full-frame at 40 MHz; scroll is a partial band, so this is achievable — but only with dirty-rect updates |
| Button → play/pause audible | **< 150 ms** | "instant" |
| Track change audible | **< 250 ms** | skip must not stutter |
| Screen off → on | **< 100 ms** | it is a lamp, not a boot |
| Cold boot → Now Playing | **< 1.2 s** | |
| Deep-sleep resume → audio | **< 300 ms** | |

Design consequences, decided now rather than discovered later:
- The **wheel ISR must never wait** on anything. It posts an event; the UI task consumes it.
- **All SD/decoder work on core 1.** A single `fopen` on the UI core is a 100 ms hitch.
- Rows are drawn from **pre-rendered glyph atlases**, not per-frame LVGL text layout, if the
  profiler says text is the cost. Measure first.
- Scroll = redraw a band, never the full screen. Full-screen redraws only on screen change.
- The framebuffer and any cache live in PSRAM; draw buffers live in SRAM.

Measured with `esp_timer` deltas logged per interaction, plus a CI-visible counter (the esp32sim
run reports p95 latencies in the console for the scripted gesture).

---

## 3. Theming: data-driven from day one

**The architectural rule:** no screen may contain hard-coded pixel positions, colours or font
sizes. Screens declare *what* to show; a theme says *where and how*. Retrofitting this later is
weeks of work, so it goes in with the first screen.

```
/themes/<name>/theme.json      colours, fonts, layout rects per screen, row metrics
/themes/<name>/fonts/*.bin     LVGL binary fonts
/themes/<name>/img/*.png       backdrop, icons, progress/bar graphics
/themes/<name>/theme.props     optional: name, author, license
```

Minimum theme surface for v1: palette (bg/fg/selection/inactive), font for rows and for Now
Playing, row height, row count, progress-bar style, backdrop image, and the Now Playing field
layout (title/artist/album/elapsed/remaining/artwork rects). That is enough to make two themes
feel genuinely different without touching code.

Ship 3 built-ins: **Classic** (4G-ish monochrome feel), **Light** (high contrast, sunlight),
**Dark** (the default).

---

## 4. Rockbox `.wps` import — what is realistic

The dream was "use Rockbox themes with a conversion on PC". **Deferred to v2** — the theme
system ships first, the importer follows. Achievable for a *useful subset*, not for parity:

| Rockbox feature | Support |
|---|---|
| Text tags (`%ac` `%al` `%ar` `%tn` `%tt` `%pc` `%pt` `%pb`) | **yes** — map to fields/progress |
| Backdrop image, bitmap fonts, `%Cl` colours, alignment | **yes** |
| Static images / album art placeholder | partly (artwork rect only) |
| Conditionals (`%?xx<…>`) | basic: show/hide a field |
| Viewports, sublines, scrolling marquees, target-specific tags, RDS | **no** |
| `.cfg` theme settings (list colours, selection behaviour) | map the palette subset |

Shape: a **PC-side Python tool** (`tools/wps2theme.py`) that parses the `.wps`, converts BMP
backdrops to PNG, converts Rockbox `.fnt` to LVGL binary fonts, and emits our `theme.json`. It
runs offline, so a bad theme cannot brick the device, and the device only ever sees JSON.

Set the expectation in the docs: *text-layout themes will convert well; anything with viewports
or scrolling will be reduced to its static equivalent.* That is still most of the popular
"while playing screen" themes.

Licensing note: theme *files* are user content, but many published themes carry their own
licence (often CC or "free to use"); the converter should copy the theme's author/licence into
`theme.props` rather than assume.

---

## 5. Playlists and favourites (no ratings)

- **Favourites** = a per-track flag in the library index (a star toggled from Now Playing or the
  row menu). Stored in the index file, not in NVS, so it survives an index rebuild by track key.
- **Playlists** = M3U8, the lingua franca of the era and of Rockbox: import from
  `/playlists/*.m3u8`, export the current queue to the same place. Paths are relative to the card
  root, so a playlist survives being copied between devices.
- **Queue** = the on-device "On-The-Go" list: add from any row, reorder from Now Playing.
- No ratings, no smart playlists, no star-based auto-lists. Named explicitly so they do not creep in.

---

## 6. Haptics and the click

The original click was a real piezo, and it is a large part of "feels like an iPod" — but it is
also a noise. Decision: **silent by default, both options available.**

- **Piezo clicker** (already on the stock jack board): LEDC square-wave burst per detent,
  enable/disable + volume in Settings.
- **Haptic motor: coin ERM**, driven by PWM through a small N-MOSFET (≈ $0.80 total), mounted
  so the case resonates rather than the PCB. One 10 ms pulse per detent, two at end-of-list.
  No LRA/DRV2605 — one motor, one MOSFET, no I²C address, nothing to tune.
- Both are driven from the same `input_wheel` event path, so they stay in sync with the scroll
  and cannot drift from the selection.
- Bounded pulses (max 1 per 25 ms) so a fast spin does not turn into a buzz.

---

## 7. What this costs the plan

| Change | Where |
|---|---|
| UI is data-driven and themed from the first screen; 3 built-in themes | P4 |
| `tools/wps2theme.py` (PC-side Rockbox importer, subset) | **v2** — not in the v1 plan |
| Latency budgets as a P1 gate, not a P5 polish item | P1 exit criteria |
| Playlists (M3U8) + favourites in the index | P4 |
| Silent by default, ERM haptics + optional piezo click | P1 circuit, P4 behaviour |
