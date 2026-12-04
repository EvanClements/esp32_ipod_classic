# CI without hardware

Two questions this answers:

1. *Does the firmware still boot, play, index, and enumerate after this change — on a machine that has never seen an iPod?*
2. *Did the UI and the memory budget regress?*

No hardware, no soldering, no bench jig. Everything below runs on a stock
`ubuntu-24.04` GitHub runner.

## What this can and cannot prove

| | Covered | Why |
|---|---|---|
| Boot chain, FreeRTOS, drivers, partition table | **yes** | esp32sim boots the real mask ROM → bootloader → app |
| Clickwheel protocol → ISR → decoder → UI state | **yes** | the wheel is a self-contained SPI master; its packet stream is fully replayable (§3) |
| ST7789/SPI panel driver, LVGL flush path | **mostly** | panel *model* is ILI9341 (ST7789 is not modelled); the SPI/`esp_lcd` path is the same |
| Library index, tag parsing, FAT on a real volume | **yes** | `--sd IMAGE` mounts a real FAT32 image; copy-on-write, so tests never dirty the fixture |
| USB MSC (enumeration, BOT, FAT reads) | **yes** | `--usb-host` scripted host: `attach`, `msc`, `capacity`, `mount`, `ls` |
| USB UAC descriptor set / composite enumeration | **partly** | `attach` reads descriptors and SET_CONFIGURATION; isochronous audio is not modelled |
| Audio *waveform* correctness, codec gain, THD | **no** | no I2S-TX capture on a custom board; ADF decoders are xtensa-only blobs |
| Battery, charger, thermal, backlight brightness | **no** | electrical/analog |
| Display legibility, viewing angle, colour | **no** | |
| Wheel *feel*, detent torque, capacitive behaviour | **no** | the touch sensing lives inside the wheel itself |
| Windows / macOS / real-phone USB behaviour | **no** | the simulated host is esp32sim's model, not an OS |

The rule that keeps this honest: **anything CI marks green is green only for
logic, not for volts.** P1 on the bench is still the gate for audio, power and
the panel.

## Tiers

| Tier | What | When | Time |
|---|---|---|---|
| 0 | Host unit tests (ASan/UBSan) for pure logic: wheel decoder, tag parsers, index builder, scroll acceleration | every push | ~1 min |
| 1 | Firmware builds (`board` + `sim` variants) + RAM/flash size gate + UI snapshots | every push | ~5 min |
| 2 | Emulated firmware in esp32sim: 5 scenarios (§5) | nightly, on demand, PR label `run-emulator` | ~8 min |
| 3 | Hardware-in-the-loop: pogo pad jig, `pytest-embedded` | P1 onwards, optional | — |

Workflows: [`.github/workflows/ci.yml`](../.github/workflows/ci.yml) (0–1) and
[`emulated.yml`](../.github/workflows/emulated.yml) (2).

## The enabling design decision: a `sim` board variant

CI cannot be bolted on at the end. Three things in the BSP make tier 2 possible,
so they belong in the first firmware commit:

1. **`bsp/boards/sim/`** — a second board variant selected by
   `sdkconfig.sim` / `CONFIG_BOARD_SIM`. Same components, same UI, same player;
   only the pin map and three backends differ:
   - **Display**: ILI9341 in `esp_lcd` instead of ST7789 (esp32sim models
     `ili9341`, not ST7789 — same SPI flush path, different init table).
   - **Buttons**: read from plain GPIOs instead of the TCA9535 expander
     (esp32sim has no TCA9535 model, and `--board custom` has no named pins, so
     the script drives them as raw GPIO numbers).
   - **Codec**: a stub that accepts I2C writes instead of ES8388, so a missing
     I2C device cannot fail the boot.
2. **Console markers** behind `CONFIG_TEST_MARKERS`, one line per milestone:
   `BOOT_OK`, `INDEX_OK n=<count>`, `WHEEL_OK idx=<n>`, `USB_OK`, `UAC_OK`.
   Tier 2 asserts with `--exit-on <marker>` (exit 0 on match, 124 on timeout).
   Keep them off in release builds — they are a test interface, not a log.
3. **A deterministic boot path**: no `esp_random()` in init, no dependence on
   wall-clock time, no unbounded retries. If the boot order changes, tier 2
   flakes and gets disabled — which is how CI dies.

`ci/run_sim.py` is the single place that knows the sim pin map and the scenario
list; it must stay in sync with `bsp/boards/sim/include/board_pins.h`.

## Why esp32sim

Verified against its docs (`docs/cli.md`, `docs/boards.md`, v0.4.0):

| Need | Mechanism |
|---|---|
| Real firmware, real boot chain | `--chip s3 --flash-image merged-binary.bin` — boots mask ROM, bootloader, app. ~30× faster than real time on S3 |
| Clickwheel stimulus | action script: `<seconds> gpio <pin> <0|1>` at emulated times |
| Battery / accessory ADC | `adc <gpio> <volts>`, `adcwave <gpio> <file> <rate>` |
| Real files on removable storage | `--sd IMAGE` (copy-on-write), `--sd-rw` when the test *wants* to write |
| PC-side sync | `--usb-host FILE` with `attach`, `msc`, `mount`, `ls`, `fat-read`… |
| Assertion | `--exit-on TEXT` → exit 0 / 1 / 124 |
| Regressions in the panel driver | `--buslog` writes SPI transactions and decoded init bytes as text |
| Dead-code in CI | `--coverage-file`, `--coverage` (block starts per function) |
| Debugging a red run | `--vcd`, `--trace`, `--profile-blocks`, `--debug lcd_cam,sdmmc,usb` |

Limits worth knowing before you plan tests around them:

- **JIT is AArch64/WASM only** — on x86_64 runners blocks run un-JITed, so budget
  generous `--timeout` values (the harness never relies on wall-clock speed,
  only on `--max-seconds` of emulated time).
- **No I2S-TX capture on a custom board** (`--i2s-tone`/`--mic-wav` are the RX
  direction). Assert on player statistics and underrun counters, not waveforms.
- **`--board socket:` (externally driven GPIO) is classic-ESP32 only** as of
  v0.4.0 — not a route for the S3 today.

## Scenario catalogue

| Name | Marker | What it proves |
|---|---|---|
| `boot` | `BOOT_OK` | boot chain, panel init, empty card, idle |
| `wheel` | `WHEEL_OK idx=<n>` | generated/replayed packets → ISR → decoder → menu index |
| `library` | `INDEX_OK n=<count>` | FAT scan + tag parse of the fixture library, within `--max-seconds` |
| `usb-msc` | `USB_OK` | composite enumeration + BOT + FAT read by a host |
| `uac` | `UAC_OK` | composite descriptor set still enumerates (risk #2's shape) |

Every scenario also fails on panic-shaped output (`Guru Meditation`,
`assert failed`, `abort()`, `Backtrace:`) — a crash must never look like a pass.

Add a scenario in one place: `SCENARIOS` in `ci/run_sim.py`, plus the matrix
list in `emulated.yml`.

## Fixtures

- `fixtures/audio/` — a handful of tiny files: MP3 with ID3v2.3, M4A with `ilst`
  atoms, FLAC with Vorbis comments, plus **deliberately broken** ones (truncated
  frame, zero-length tag, 500 KB APIC) for the parser fuzz tests.
- `fixtures/wheel/` — packet captures from the P0 logic-analyser session, one
  hex packet per line. These become both tier-0 golden vectors and tier-2
  stimulus, which is why P0 should capture a few gestures.
- SD image — built per run by `ci/sdcard/mkfixture.sh` (superfloppy FAT32, fixed
  volume ID) so it is reproducible and cheap to rebuild.

`ci/wheel/record_to_script.py` converts a capture into esp32sim's action script,
synthesising the SCK/MOSI waveform bit by bit (LSB-first, sampled on the falling
edge, 55 kHz, 682 µs slots). It has a `--selftest` that fails if the bit order or
the edge timing ever drifts — it runs in the lint job.

## UI snapshots (tier 1)

`lv_snapshot_take()` renders a widget tree to a buffer with no display and no
window, so screenshots are deterministic on a headless runner. Test shape:

1. build the screen in the host build (`sim/`),
2. inject a fixed input sequence (wheel deltas, keys),
3. `lv_obj_update_layout`, snapshot, write PNG,
4. compare against `sim/golden/*.png` with a small per-pixel tolerance and a
   pixel-difference budget (antialiasing shifts by a pixel between font
   versions; a 0.1 % budget catches real regressions without flaking).

Regenerate goldens deliberately: `ctest -R snapshot --update-golden`.

## Local use

```sh
# tier 0/1
cmake -S tests/host -B build/host -DCMAKE_BUILD_TYPE=Debug && cmake --build build/host && ctest --test-dir build/host

# tier 2
ci/sdcard/mkfixture.sh build/fixture.img
python3 ci/run_sim.py --sim ~/tools/esp32sim/esp32sim --flash build/sim/merged-binary.bin
python3 ci/run_sim.py --only wheel --wheel-capture fixtures/wheel/scroll.hex
python3 ci/run_sim.py --only boot --dry-run      # see the exact command lines
```

When a run fails, `build/sim-logs/<scenario>.{log,buslog,coverage}` is written.
The buslog is plain text on purpose: you can read the panel's init sequence and
the GPIO edges without a waveform viewer.

## Maintenance rules

- Bump `ESP32SIM_VERSION` deliberately, in its own commit — a new emulator
  version is a change to your test oracle.
- `ci/size_budget.json` starts as a placeholder; recalibrate once at the end of
  P1 with `ci/check_size.py --update` and never loosen it silently.
- If a tier-2 scenario becomes flaky, fix the determinism in the firmware, not
  the timeout. Flaky CI on a project this size gets switched off and then it is
  worth nothing.

## Later: hardware-in-the-loop

Once P1 has a board, `pytest-embedded` over the USB-serial-JTAG port runs the
same logic tests on silicon and compares against the emulator run. That is where
audio, power and the panel stop being assumptions. It stays optional: the
project must never depend on a device being plugged in.
