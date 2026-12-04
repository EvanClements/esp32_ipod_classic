# Audio quality and the listening experience

This is the document that outranks the others. If audio quality and distraction-free
listening are the point, then two things follow: **the analog chain is the product**, and
**every feature that adds a decision or a notification is a regression.**

Emulators, Wi-Fi, Bluetooth and apps are all secondary to these two things.

---

## 0. The load, and the bar

- **Test load: KZ ZSN Pro** — a hybrid-driver IEM, roughly **24 Ω and ~112 dB/mW**. That is a
  *sensitive, low-impedance* load, which reverses the usual priorities: **noise floor and output
  impedance matter far more than power.** A player that is "loud enough" but hisses is a failure
  here.
- **Output impedance target is therefore < 0.5 Ω**, not "< 1 Ω": multi-driver IEMs have a
  wildly varying impedance curve, so a 20 % source impedance can shift the frequency response by
  a decibel or two — audible as "wrong", and exactly the kind of thing that makes a DIY player
  feel amateur.
- **The bar to beat: Apple Music + Anker wireless earbuds.** Not on measurements alone — on the
  whole experience. A wired transparent chain should win comfortably on sound; the risk is
  losing on *feel* (see `docs/ui.md` §2).

## 1. What actually determines what you hear

In order of effect, for a portable player:

1. **Your headphones** — not ours to solve, but it sets the target (16–300 Ω).
2. **The analog chain around the codec** — entirely ours: power, ground, layout, amp, jack.
   This is where 80 % of the engineering effort belongs, and where cheap players lose.
3. **The DAC itself** — modern parts are all "good"; the spread between a €1 and a €30 part
   is far smaller than the spread between a good and a bad layout.
4. **The digital chain** — bit-exact decode, no resampling, no DSP by default. Easy.

A well-laid-out ES8156 beats a badly-laid-out ES9038 every time. So: layout first, codec
second, and *measure*, because "sounds good" is not a specification.

**Transparent, not "Wolfson character".** The 4G/5G reputation comes from a neutral codec in a
well-behaved analog system, not from a magic warmth; deliberately colouring the output would be
forcing an opinion on the listener. So: flat path, no always-on DSP, EQ optional and off. The
one thing we *do* borrow from the original is the discipline around the analog ground.

---

## 2. The chain

```
   S3 I2S (44.1 kHz, 16/24-bit)
        │  BCLK · LRCK · SDOUT · MCLK (11.2896 MHz)
        ▼
   ┌─────────┐   LPF/HP amp    ┌──────────────┐
   │ codec   ├────────────────▶│ 3.5 mm jack  │──▶ 16–300 Ω
   │ (DAC)   │                 └──────────────┘
   │         ├────────────────▶ 30-pin line-out (AC-coupled)
   └────┬────┘
        │ AVDD ← low-noise LDO (3.3 V) ← buck
        │ DVDD ← 3.3 V digital
        └── GND → single star point at the jack
```

Two supplies, one ground reference, and the jack defines where "ground" is.

---

## 3. Codec choice

| Option | DAC class (approx, datasheet) | HP amp | Control | Extras | esp_codec_dev | Verdict |
|---|---|---|---|---|---|---|
| **ES8156** | ~110 dB SNR | yes | I²C + I²S | none | **yes** | **v1 recommendation** — one chip, good DAC, I²C volume/mute, cheap |
| ES8388 | ~100 dB | yes | I²C + I²S | stereo **ADC** | yes | only if you want the ADC (UAC *input*, dock line-in recording) |
| **PCM5102A + TPA6132A2** | 112 dB, THD+N −93 dB | separate | **no I²C** (pin-strapped) | none | PCM5102 via sw codec | **max measured quality**, two chips, no volume register |
| ES9038Q2M | 129 dB | no | I²C + SPI | — | via custom | overkill: power, cost, layout sensitivity, no HP amp |
| ES8389 | ~110 dB class | yes | I²C + I²S | ADC | yes | newer, worth pricing against ES8156 |

**Status of the decision: open, and testable now.** A **PCM5102A breakout is already on hand**,
so the DAC half of the bake-off can start immediately. Two notes: the PCM5102A is a *line*
output (2.1 V RMS) and must not be asked to drive 24 Ω IEMs directly — it needs
**TPA6132A2-class amp** (~$4–8 breakout: the "differential-balanced stereo HP amp,
2.3–5.5 V" boards are the right part) to be a fair comparison; and it runs **without MCLK**
(deriving its clock from BCLK), which is both a pin saved and one less jitter path to worry
about. Its lack of an I²C volume register is fine: volume is already done in 32 bits (§5).

**Provisional: ES8156 for one chip, PCM5102A + amp if the measurements say so.** It keeps one chip, gives a hardware volume register (analog-domain
attenuation, which matters at low listening levels), and is supported by `esp_codec_dev` in
ADF. What we give up is the ES8388's ADC — i.e. the optional UAC *input* and dock line-in
recording. That was a bonus, not an objective. If quality is worth two chips and no I²C
volume, PCM5102A + TPA6132A2 is the higher-ceiling path, and it is a BOM swap plus passives,
not a redesign.

---

## 4. Clocking and rates

- **44.1 kHz native, always.** No SRC in the playback path. ADF inserts none unless asked.
- **MCLK** = 256 × fs = 11.2896 MHz, from the S3's I²S APLL. Jitter is adequate for portable
  listening; measure rather than mythologise. If a measurement ever shows a problem, the fix
  is an external oscillator, not a different codec.
- **UAC mode pins I²S to the host rate** (48 kHz default). Switching modes re-inits the
  codec — accept a 20 ms ramp, not a pop.
- 16-bit vs 24-bit: 16-bit is transparent for playback at sane volumes *if* volume is done in
  a wider domain (§5). 24-bit costs nothing in I²S bandwidth; take it if the codec is happy.

---

## 5. Volume architecture — where cheap players lose quality

This is the single most common audible defect in DIY players: a 16-bit multiply in the
sample path, at low volume, with zipper noise.

- Do volume in **32-bit** before the DAC, or use the codec's own DAC/analog volume register
  with a fade. Never `int16 * gain >> 15` per sample with a static gain.
- **Ramp**: 20–30 ms fade-in/out on play, pause, track change, plug/unplug, and mode switch.
  This is what removes pops, and it costs ten lines.
- **Taper**: logarithmic, ~1 dB steps, 60+ steps, and verify **channel balance at low
  settings** (a real, measurable defect when digital volume is applied asymmetrically).
- Keep 3–6 dB of headroom rather than normalising to 0 dBFS; clipping in the DAC is worse
  than being 3 dB quiet.
- With the screen off, the **wheel is the volume knob** — see §11. That is the feature that
  makes a player feel like a player.

---

## 6. Analog layout rules

The ones that actually matter, in the order they bite:

1. Put the codec, the jack and the analog LDO on the **opposite edge** from the buck
   converter, the charger and the SD slot.
2. **Star ground at the jack.** Analog pour under the codec, tied to the digital plane at
   exactly one point. The jack's ground is the reference for everything you can hear.
3. **Separate AVDD via a low-noise LDO** (TPS7A20xx class) with 10 µF + 100 nF + a ferrite
   from the 3.3 V rail. Do not feed the analog pin from the buck node.
4. Keep the **DC/DC switching loop** (inductor, input cap, output cap) tight and far from
   the analog area; no traces under the inductor; no analog return sharing that copper.
5. **SPI display lines are the #1 practical noise source.** Series resistors, distance, and
   a ground guard; expect coupling and test for it (§7). 40–80 MHz into a flex cable next to
   an audio trace is a radio transmitter.
6. **I²S lines**: short, series resistors 22–33 Ω, ground-guarded; MCLK the most sensitive.
7. Jack: the 4th (remote) contact needs a pull-up and an ADC or comparator, plus ESD. The
   plug-detect switch goes to the expander.
8. **Battery and charger away from the codec**; the charger is the worst 1 kHz-and-up
   offender while charging.
9. Follow the codec datasheet's decoupling placement literally — they are not decorative.
10. Dock line-out: AC-coupled, series resistor, short-circuit tolerant.

---

## 7. The test that catches real problems: play silence

Play a digital-silence file at 100 % volume with 32 Ω headphones and listen, then measure:

| Condition | Target | Why |
|---|---|---|
| screen off | inaudible, < −95 dBFS noise | baseline |
| screen on, full white | **< −90 dBFS** | proves the SPI panel isn't in your audio |
| SD card writing | no change | proves the SD bus isn't |
| charging | **< −85 dBFS** | proves the buck/charger isn't |
| USB plugged into a PC | no change | proves USB isn't |
| volume at minimum, playing | no hiss, no zipper | proves the volume path |

If the display test fails, it is a layout problem and no firmware change fixes it. This test
belongs at the end of P1, before the PCB is committed.

---

## 8. Acceptance criteria (measurable)

| Parameter | Target | How |
|---|---|---|
| THD+N @ 1 kHz, 0 dBFS, 32 Ω | < 0.01 % (< −80 dB) | REW, loopback |
| SNR, A-weighted | > 100 dB | REW |
| **Noise, KZ ZSN Pro, 100 % volume, silence** | **inaudible** — the primary IEM test | listen, then measure with a −40 dB pad |
| Output impedance | < 1 Ω | 1 kHz, 32 Ω vs open-load level drop |
| Crosstalk @ 1 kHz | < −80 dB | REW, one channel driven |
| Frequency response 20 Hz–20 kHz | ±0.5 dB | REW |
| Max output into the **reference load** (24 Ω) | **≥ 0.7 V RMS** clean (≈ 126 dB SPL on the KZ — plenty) | scope/REW at clip onset |
| Max output into 300 Ω | measured and **documented**, not promised: a 3.3 V charge-pump amp tops out around 0.8 V RMS; 300 Ω cans want a **5 V amp rail** (a v2 decision, not a v1 promise) | REW |
| Volume steps | ≥ 60, ±0.5 dB channel match | stepped measurement |
| Pop on play/pause/plug | below audibility, < −70 dBFS | capture with a mic/loopback |
| Gapless, same album | < 10 ms gap | test tracks with known transitions |
| Button → pause latency | < 150 ms | feels instant |
| Resume from deep sleep | < 300 ms to audio | stopwatch/log timestamps |

These are the P1 and P5 gates. "It plays" is not a gate.

---

## 9. The measurement rig (~$150–250, one-time)

- A USB audio interface with a decent ADC: Focusrite Scarlett Solo/2i2 or MOTU M2.
- A 3.5 mm → dual TS cable, and a **loopback** cable (output → input).
- Dummy loads: 32 Ω and 300 Ω, 0.25 W (two of each, wired as a stereo load).
- **REW** (free) for THD+N, SNR, FR, crosstalk; a 1 kHz 0 dBFS and a −60 dBFS test tone;
  a silence file.
- Optional: a cheap USB scope for clip-onset and pop capture.

### The P1 bake-off kit (order these together)

| Item | Why |
|---|---|
| **PCM5102A breakout** | already on hand — the DAC half |
| **TPA6132A2 breakout** (DirectPath, no output caps, gain set by resistors). The common ~$4 "TPA6132 differential-balanced stereo HP amp, 2.3–5.5 V" board is the right part — see the checks below | the amp half |
| **ES8156 breakout** | the integrated-amp contender |
| 3.5 mm TRS breakout + the KZ ZSN Pro | the actual load |
| 2 × 32 Ω and 2 × 300 Ω resistors | dummy loads for measurement |

Why the amp matters: the PCM5102A is a **line** output (2.1 V RMS). Asked to drive 24 Ω
directly it will be loud and distorted, which would not be a fair fight against the ES8156's
integrated amp. The comparison that matters is **hiss at 100 % volume on a silent track** and
**output impedance** (measure the level drop into 24 Ω vs open), not "which is louder".

Three checks when a cheap TPA6132 board arrives:

1. **Marking.** It must be **TPA6132A2** — the A2 is the DirectPath charge-pump version with no
   output capacitors (low output impedance, no bass roll-off into 24 Ω). A board with output
   electrolytics is a different animal and not the comparison you want.
2. **Input configuration.** "Differential-balanced" boards often expose `L+/L−/R+/R−`. Driven
   from a single-ended PCM5102A, tie each `−` input to ground through a capacitor (not floating —
   floating inputs oscillate), and expect ~6 dB less gain. Silkscreen with `L/R/GND` only is
   simpler and fine.
3. **Supply decides the ceiling.** At 3.3 V the charge pump limits output to roughly 0.8 V RMS;
   at 5 V about 1.2 V RMS. For the KZ IEMs 3.3 V is already +14 dB more than needed, but if you
   ever want 300 Ω cans the final design needs a **5 V amp rail** — that is the one measurement
   here that changes the BOM rather than the verdict.

This turns "audio quality" from an aspiration into numbers in a file, per build. It is the
highest-value $200 in the project.

---

## 10. Playback features that matter, and the ones to skip

**Required:**
- **Gapless** — consecutive album tracks must flow. Decoder pre-open, no re-init between
  tracks, no silence padding.
- **Resume exact position** per track, across power cycles.
- **ReplayGain / track gain** from tags, applied in the 32-bit domain.
- **Instant skip** — next/prev measured in tens of milliseconds, not "after the buffer".

**Wanted, default off:**
- 5-band EQ (biquads on the FPU; negligible cost).
- Crossfade.

**Deliberately absent:** bass boost, "3D", loudness, any always-on DSP. A flat, unprocessed
path is the quality feature.

---

## 11. The UX contract

Distraction-free means the device asks nothing of you. Concretely:

- **Boot to where you left off**, playing or paused, in under a second. Deep-sleep resume
  under 300 ms.
- **Screen off by default while playing.** Wake on wheel touch or click. A music player
  should not glow at you.
- **With the screen off:** wheel = volume, centre = pause, prev/next = track. No looking.
- **Unplug headphones → pause; replug → resume.** Configurable, on by default.
- **No network, no pairing, no notifications, no dialogs, no "are you sure?"** The only
  interruption is a low-battery warning.
- **Library navigation:** acceleration-tuned scroll, alphabetical jump, artists / albums /
  genres / playlists / recently added / shuffle all. No search box without a keyboard.
- **Never lose your place**: journal position every few seconds to RTC RAM or NVS, and to SD
  on shutdown.
- **Library loading must not require opening the device.** This is a hardware decision and a
  real UX risk: the microSD has to be reachable — and the bottom end cap is the place, since
  it is already a separate plastic part and only ~30 mm of its 61.8 mm edge is used by the
  dock and the jack. Print a replacement cap with a card slit (and a USB-C opening if you
  want one); no cutting. USB is 12 Mbit/s (≈1 MB/s), so "plug in and sync" is a
  several-hour job for a real library. See PLAN §7.1 and §9.4.
- **Honest battery percentage**, and the device runs from USB with no battery or a dead one.

---

## 12. Reviving the device: reversibility and serviceability

The goal is not "sustainability" in the abstract — it is that *these* iPods (3G, 4G, 5G)
keep working, look right, and can be worked on again in ten years. That sets a specific
bar: **the modification should be reversible**, and the original parts should survive.

What makes a device stay out of a drawer:

- **Reuse:** case, jack, clicker, hold switch, dock connector, and the wheel (the wheel is
  the only genuinely irreplaceable feel in the device).
- **Servicable cell**: a standard 3.7 V pouch with solder tabs, a documented part number,
  and a bay sized for sizes that will still exist in five years. Not a glued pack.
- **Connectors, not glue**; test pads; no potting; published schematic, BOM and firmware —
  that is the real longevity move, because it lets the next person fix it.
- **Runs without a battery** (USB power) so a dead cell is not a brick.
- **No secure-boot lock, UART rescue pads** — the device must be recoverable in ten years
  with a USB cable.
- **Keep the 30-pin**: old docks and line-out accessories keep working — that is both UX and
  one less obsolete accessory.
- **Never cut the original parts.** Print a replacement bottom cap (with the microSD slot, and
  optionally a USB-C opening) instead of cutting the plastic; print bezel/gasket carriers
  (§11) instead of gluing. The original cap goes in a bag with the donor board, so the device
  can be put back to stock.
- **Document a restore path**: keep the original mainboard, battery and flexes; note the
  screw order and any adhesive that was replaced.

---

## 13. What this changes in the plan

| Change | Where |
|---|---|
| Objectives reordered: audio quality + UX are the gates; apps are optional | PLAN §0 |
| Codec: **ES8156** (was ES8388); the UAC *input* bonus is dropped | PLAN §3, §8, §12 |
| P1 gate is the silence test + THD/SNR numbers, not "plays for an hour" | PLAN §10 |
| P5 becomes UX polish + measurement, apps move to "later" | PLAN §10 |
| New risks: SPI/display noise; quality unverifiable without a rig | PLAN §11 |
| New shopping-list item: the measurement rig (§9) | PLAN §10 |
| microSD reachable without opening the case — via a **printed replacement end cap**, which can keep the dock too | PLAN §7.1, §9.4 |
| Family scope: one design core, per-generation layouts, reversible mods | PLAN §1.1 |
