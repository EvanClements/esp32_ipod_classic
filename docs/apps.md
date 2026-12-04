# Apps: launcher, ABI, and what can actually be loaded

Short answer: **copy Snail OS's *shape*, not its mechanism.** Their app interface
(`enter/leave/key/draw/tick`, host owns every peripheral) is the right contract for this
device, and their conclusion — compiled apps must live in the firmware image — is forced
by the hardware, not by taste. We have one option they don't (a 16 MB flash and an S3 that
can execute from PSRAM), so we can make compiled apps *installable* later without
reflashing. We should not build a dynamic ELF loader.

---

## 1. What Snail OS does, and why

Snail OS runs on an **ESP32-C3** e-ink device. Two app kinds:

| | Card app | Compiled app |
|---|---|---|
| Form | a `.lua` file in `/apps` on the SD card | a folder in the firmware source + one `#include` |
| Runs on | a Lua VM compiled into the firmware | the firmware itself |
| Install | copy a file | **reflash** |
| Hardware | none — no SPI, GPIO, filesystem paths, no coordinates | none either — the kernel owns the display and buses |

Their `XtApp` interface, verbatim from `/dev/compiled`:

```c
struct XtApp {
  const char* id;      // stable, <= 10 chars
  const char* name;    // launcher label
  const char* icon;
  const char* hint;    // footer text — the KERNEL draws this
  uint16_t flags;
  void (*enter)(XtAppCtx&);
  void (*leave)(XtAppCtx&);
  bool (*key)(XtAppCtx&, XtKey);
  void (*draw)(XtAppCtx&, XtFrame&);   // paints CONTENT only
  void (*tick)(XtAppCtx&);
};
```

And the reason compiled apps cannot be loaded at runtime, in their words: *"the SD card is
not in the CPU's address space"* — the C3 XIPs from flash through the MMU, so no
instruction can ever be fetched from an SPI SD card. That is why the Lua VM exists at all:
the file on the card is *source*, and the interpreter that runs it is in the image.

Two things to steal: **the callbacks** (five functions, host owns truth) and **the sandbox
rules** (apps get services, never peripherals — which is also what makes a launcher
overlay, a volume HUD or an installable-app model possible later).

One thing not to steal: the **manual `#include`**. We can do zero-touch registration with a
linker section, so adding an app is "drop a component in `apps/` and build":

```c
static const ipod_app_t app = { .id = "nes", ... };
IPOD_APP_REGISTER(app);   // __attribute__((section(".ipod_apps"))) + KEEP in the LD script
```

---

## 2. Our device is not their device

| | Snail OS (X3) | This project |
|---|---|---|
| SoC | ESP32-C3, 400 KB SRAM, **no PSRAM** | ESP32-S3, 512 KB SRAM, **8 MB octal PSRAM** |
| Flash | small, single bank | **16 MB**, room for several full images |
| Display | 528×792 e-ink, component toolkit | 320×240 colour, **raw framebuffer** wanted for emulators |
| Usable heap | ~64 KB (their stated constraint) | ~180 KB internal + megabytes of PSRAM |
| Load | XIP from flash only | XIP from flash, **or** XIP-from-PSRAM (`CONFIG_SPIRAM_XIP_FROM_PSRAM`, exists in IDF 5.5), **or** full images in spare partitions |
| App types | documents, small tools | **NES emulator, DOOM** — raw pixels, raw audio, ~240 MHz of compute |

So the C3's "reflash for every compiled app" is *not* our only option — but it is still the
right *first* option, because the ABI is the expensive part and the loader is not.

---

## 3. The four loading models

| Model | Where the code runs | Install without reflash | Speed | Isolation | Realistically |
|---|---|---|---|---|---|
| **A. Link-time** (Snail's compiled app) | flash XIP | no | full | none | **v1** — do this |
| **B. Firmware banks** (each app = a full image in its own partition, launcher reboots into it) | flash XIP | **yes** (write image to a partition) | full | strong (reboot) | **v2** if you want installs |
| C. Dynamic ELF → PSRAM | PSRAM | yes | **2–4× slower for code** | none (no MMU/MPU isolation) | only if you truly need plugins |
| D. Scripting (Lua / WASM) | interpreter in firmware | yes, trivially | interpreter-bound | sandboxed | orthogonal — fine for *tools*, useless for emulators |

Notes that decide it:

- **C is a project, not a feature.** ESP-IDF 5.5 has **no `esp_elf` component** on Xtensa;
  the only ELF-loading test in-tree is a GDB/JTAG debug path, not a product loader. You
  would write relocation, symbol export, PSRAM allocation and cache maintenance yourself,
  permanently. And it is *slower* on exactly the workloads you named: emulator cores are
  compute-bound, and executing from PSRAM with the cache costs multiples of XIP-from-flash.
- **B gets you installability without that.** An app image in a partition executes at full
  speed, and switching is `esp_ota_set_boot_partition()` + reboot (~0.5 s) — the standard
  A/B mechanism you already have partitions for. Cost: each app image carries its own copy
  of IDF (+ADF if it needs audio), ~1 MB. With 16 MB flash that is affordable.
- **A is enough to prove the ABI.** Build the launcher, one real app and the emulator this
  way; if installability never becomes a requirement, you are done and you never wrote a
  loader.

---

## 4. The ABI (the part that must be right now)

Apps never touch the panel, I²S, I²C, SD or the expander. They get a **host table** of
function pointers and a handle to their own arena. Versioned, so model A today and model B
tomorrow host the same source.

```c
// apps/host_api/include/ipod_app.h  (sketch)
#define IPOD_APP_ABI 1

typedef struct { uint16_t w, h; uint16_t *px; size_t stride; } ipod_fb_t;   // RGB565, PSRAM

typedef struct ipod_host {
  uint32_t abi;                       // == IPOD_APP_ABI
  void*    (*alloc)(size_t bytes);    // PSRAM arena, capped per app
  ipod_fb_t* (*fb_acquire)(void);     // full-screen 320×240 back buffer
  void     (*fb_present)(int x, int y, int w, int h);   // DMA to panel, blocks until done
  void     (*vsync_wait)(void);       // frame pacing (also used as the app's clock)
  uint64_t (*now_us)(void);
  int      (*audio_open)(uint32_t rate_hz, bool stereo); // exclusive: player pauses
  size_t   (*audio_write)(const int16_t *pcm, size_t frames);
  void     (*audio_close)(void);
  bool     (*key_down)(ipod_key_t k); // edge and level, no interrupts required
  int      (*wheel_delta)(void);      // consumed by the call, spinner-style
  void     (*log)(int level, const char *fmt, ...);
  // storage stays scoped: nothing outside /roms and /save/<id>/
  FILE*    (*rom_open)(const char *name);
  bool     (*save_write)(const char *name, const void *buf, size_t len);
  bool     (*save_read)(const char *name, void *buf, size_t len);
} ipod_host_t;

typedef struct {
  uint32_t abi;
  const char *id, *name;      // id: NVS namespace, /save/<id>/, log tag
  const char *icon;           // launcher glyph
  uint32_t ram_kb;            // declared arena; refused if unavailable
  void (*enter)(ipod_host_t*);
  void (*leave)(void);
  bool (*key)(ipod_key_t);    // return false to exit to the launcher
  void (*draw)(void);         // optional, if the app wants a frame callback
  void (*tick)(void);
} ipod_app_t;

IPOD_APP_REGISTER(app);       // linker section, no #include to edit
```

Design rules that matter more than the exact signatures:

1. **The host owns the panel.** `fb_present()` is the *only* way pixels reach the glass, so
   the display arbiter (LVGL vs app) lives in one place and can composite a system overlay
   later. `lv_snapshot`-style tests and CI goldens keep working.
2. **Audio is exclusive.** An app that opens audio pauses the player; `leave` resumes it.
   Mixing music under an emulator is a v2 problem, not a v1 one.
3. **Memory is declared and capped.** `ram_kb` is checked against a free-PSRAM budget
   before `enter`; a refused app shows a message instead of starving the player.
4. **Keys are polled, not interrupt-driven.** The wheel ISR belongs to the host; emulators
   want a stable snapshot per frame, not callbacks in the middle of a scanline.
5. **ABI version checked at launch**, and the launcher refuses mismatches — cheap now,
   essential once model B exists.

### 4.1 Framebuffer formats the chosen ports actually need

Both target ports emit **8-bit paletted** frames, not RGB565: nofrendo hands you a
`bitmap_t` of palette indices with a 256-entry palette, and PrBoom's screens are a
`byte*` plus a palette. They also render at *their* resolution (NES 256×240, DOOM
320×200) and let the platform scale.

So `fb_acquire` takes a format, and `fb_present` owns scale + palette conversion:

```c
typedef enum { IPOD_FB_RGB565, IPOD_FB_PAL8 } ipod_fb_fmt_t;
typedef struct { uint16_t w, h, stride; void *px; ipod_fb_fmt_t fmt; } ipod_fb_t;
ipod_fb_t* fb_acquire(ipod_fb_fmt_t fmt, int w, int h);  // stride is host-chosen
void fb_present(int x, int y, int w, int h);             // scale + LUT -> SPI DMA lines
```

Why this matters, in numbers:

- A PAL8 320×200 frame is **64 KB** of writes per frame instead of 150 KB — less PSRAM
  bandwidth and less cache pressure on exactly the code that is already slow.
- The conversion is done **once per row, into the SPI DMA buffer**, which is what the
  proven ESP32 NES port does (`spi_lcd.c`: per-line palette→RGB565 into a DMA buffer, with
  an optional bilinear X-stretch, 60 fps over 80 MHz SPI). Copying that structure means the
  expensive LUT work overlaps with the DMA transfer instead of costing a frame.
- Nearest-neighbour X-stretch (256→320) and letterbox/pillarbox become **host** policy: two
  apps, one implementation, and the app never knows the panel is 320 wide.

This is the one place where choosing the ports changed the ABI — worth doing before any app
code exists.

---

## 5. What the two target apps actually need

| | NES | DOOM |
|---|---|---|
| Frame | 256×240, ~60.1 Hz | 320×200, 35 fps cap |
| On a 320×240 panel | pillarbox (32 px bars each side) — integer-free, no distortion | letterbox (20 px top/bottom) or stretch |
| Pixels | 256×240×16 = 120 KB per frame | 320×200×8 indexed = 64 KB, then palette |
| Audio | APU → 44.1 kHz mono 16-bit | SFX/music → 11–22 kHz mono |
| RAM | 64–128 KB + ROM (map from SD into PSRAM) | zone allocator 2–4 MB (PSRAM), WAD **streamed from SD** |
| Code placement | **XIP from flash** — not PSRAM | same |

Bandwidth check: a 320×240 RGB565 frame is 150 KB; the SPI panel at 40 MHz moves 5 MB/s,
so ~34 full frames/s; at 80 MHz, ~68. Both apps fit the pipe if the app renders *into* the
back buffer and the host DMA-flushes it once per frame. Scaling 256→320 and 200→240 is
cheap nearest-neighbour on the way out — do it in `fb_present`, not in the app.

Expectation setting: DOOM needs a fixed-point renderer and reduced view size to be
playable on an LX7; it is a "it runs, it's fun, it's not 1993 on a 486" project. NES is
comfortable. Neither should be built with `CONFIG_SPIRAM_XIP_FROM_PSRAM`.

---

## 6. Lifecycle, crashes, and the things a launcher must survive

- **Crash containment.** There is no MMU isolation: a bad app panics and reboots. Make that
  a *feature*: an NVS flag `app_running=<id>` is set on `enter` and cleared on `leave`. On
  boot, if the flag is set, the launcher reports "NES crashed" and offers "start anyway" —
  the standard retro-handheld UX.
- **Safe mode.** Hold Menu (or the hold switch) during boot → skip autostart, never launch
  the crashing app.
- **Autostart.** Optional per-app "start at boot", which is how a dedicated NES-in-an-iPod
  gets built without touching firmware.
- **Watchdog.** Apps get the TWDT; a stalled `tick`/frame is a crash, not a hang.
- **Exit path.** BACK-equivalent (Menu + wheel click, or hold switch) always leaves, even if
  the app's `key` handler misbehaves — the host checks before dispatch, exactly as Snail
  keeps BACK away from the app.

---

## 7. If and when to add installable compiled apps (model B)

Trigger: you want someone else — or you, on the train — to add an app without a build host.
Then, without changing the ABI:

1. Partition table: `launcher` (4 MB), `app_a` (3 MB), `app_b` (3 MB), `storage` (4 MB).
2. Launcher lists `/apps/*.app` manifests (`id`, `name`, `icon`, `abi`, `sha256`, size) and
   writes the image into a free slot via `esp_partition_write`.
3. "Launch" = `esp_ota_set_boot_partition(slot)` + `esp_restart()`. The app's `leave` sets
   the boot partition back to the launcher and restarts.
4. Each app image is a normal ESP-IDF project that compiles `host_api` + the app and
   nothing else it does not need.
5. Costs: ~1 MB flash per app, one reboot each way (~0.5 s), settings via NVS namespaces,
   and a versioned manifest format. All of it reversible.

What you give up with model B: shared playback across app switches, and a single OTA image
(three images to update). Both are acceptable for a device whose primary mode is the player.

---

## 8. Where this lands in the plan

| Phase | App work |
|---|---|
| **P3** (schematic/firmware skeleton) | `apps/` registry + `host_api` header + a `hello` app; display arbiter and audio-exclusive rule |
| **P4** (firmware v1) | launcher screen in LVGL; one in-tree app that uses `fb_acquire`/`present` at 60 fps (a test pattern generator is enough); crash flag + safe mode |
| **P5/P6** | first real app: NES (pillarbox, APU audio, ROM from SD) as the ABI's proof; DOOM after |
| later, optional | model B installs; Lua-style scripting only if you ever want untrusted apps |

CI hookups (cheap, because the app is in the image): a `CONFIG_TEST_APP` that draws a fixed
pattern, presents ten frames and exits → one more esp32sim scenario asserting `APP_OK`, plus
a UI snapshot golden, plus a size-budget delta so a new app cannot silently eat the arena.

---

## 9. Open questions

1. **Launcher placement:** a home screen in the main LVGL UI (apps as tiles), or a separate
   minimal launcher image that reboots into the player? The latter is what model B forces.
2. **Autostart policy:** does an app get to own the device at boot (a "console mode" iPod),
   or is the player always the default?
3. **Wheel semantics for games:** spinner (Pong/Arkanoid), or mapped to left/right only?
4. **Do you actually want third-party apps**, or just your own? Model A answers "mine"
   forever; model B is only worth its complexity for "someone else's".

## 10. Target ports, vetted

Two specific ports were chosen as the reference apps. Facts from their repos:

| | **NES**: `CornN64/nesemu` | **DOOM**: `AmirhoseinMasoumi/ESP32-DOOM` |
|---|---|---|
| Core | nofrendo (Matthew Conte) → SpriteTM's ESP-IDF port → Arduino-IDE build | PrBoom |
| Framework | **Arduino IDE** (`.ino` + `src/`) | **ESP-IDF v5.3+** (already the right shape) |
| Target | classic ESP32 (WROOM), 240 MHz | ESP32-WROVER, 240 MHz |
| Display | ILI9341 320×240, SPI **80 MHz**, separate task, per-line palette→565, optional bilinear stretch | ST7789V 240×280 or ILI9341 320×240, SPI |
| Output format | 8-bit palette (`myPalette[256]` → RGB565, byte-swizzled) | 8-bit paletted screens (PrBoom) |
| Audio | yes — **I²S** (the README warns pins 25/26 are I²S, i.e. internal-DAC I²S mode) | **none**: `i_stubs_esp32.c` stubs every `I_*Sound*` call |
| Input | NES/SNES/PSX gamepads, or raw GPIO buttons | serial keyboard at 115200 baud |
| Storage | SD card (SPI), ROM menu | WAD in a **16 MB flash partition** (`partitions.csv`), 3 MB PSRAM confirmed |
| Reported performance | 60 fps with interlace + X-stretch at 80 MHz | **~6–10 fps** ("limited by the game engine, not the display") |
| Licence | repo says **Apache-2.0** | **GPLv2** (PrBoom) |

### 10.1 What each needs to run here

**NES — the honest port is small.** Keep `nes6502.c`, `nes_ppu.c`, `nes_apu.c`, `nes_mmc.c`,
`mappers/`, `mmc5_snd.c`, `vrcvisnd.c`, `fds_snd.c`, `nes_rom.c` (that is the emulator).
Replace `spi_lcd.c` (~49 KB of Arduino/SPI/GPIO driver, i2s setup, `myPalette`) with:
`fb_acquire(PAL8, 256, 240)` + `fb_present()`, and `host->audio_open(44100,false)` +
`audio_write()` in place of the I²S/timer code. `Controller.c` becomes `key_down()`. Drop
`gui.c`/`menu.c`/`intro.c`/`pretty_effect.c` in favour of the launcher. Roughly **2–3 days**
for the shims, most of it in audio timing.

**DOOM — already ESP-IDF, but it is a demo, not a port.** `main/i_stubs_esp32.c` is the
entire platform layer, so the display and input swap is a day's work. Two caveats that
change the plan rather than the code:

- **No sound at all** in that port. Making it audible means writing `I_StartSound` /
  `I_UpdateSound` and a DMX-lump mixer (~200–400 lines) against our codec. Music (MIDI/OPL)
  is out of scope.
- **~6–10 fps on an ESP32-WROVER.** The S3 should be somewhat better (LX7 IPC + octal
  PSRAM instead of quad) but this is a curiosity that runs, not a playable port. Plan it as
  "the ABI's stress test", and do not promise 35 fps.

### 10.2 Licensing — decide this before either app is linked

- **PrBoom is GPLv2**, so linking that DOOM port makes the whole firmware GPLv2. For a
  personal build that is fine; it does mean published binaries come with source, and the
  firmware can never be closed while DOOM is in it.
- **The NES repo's `LICENSE` says Apache-2.0, but it is a nofrendo derivative and nofrendo is
  GPLv2.** Treat it as GPLv2 until the maintainer clarifies in writing — an Apache header on
  GPL-derived code is not something you can rely on if you ever distribute.
- Both are coherent with the plan's assumption that this is a **personal, source-available
  project** (same acceptance as the Rockbox note). If you ever want a closed product, the
  emulators must be separate images (model B) with their own licence, not linked into one
  binary — which is one more argument for keeping the app boundary clean.
- The DOOM **shareware WAD is redistributable but not commercial**; the full WAD is
  licensed, not free.

### 10.3 What this means for the build order

1. ABI with `PAL8` + scalable `present` (both ports need it, and it is cheapest now).
2. NES first — it proves the ABI, the audio path, the scaling policy and the 60 fps claim.
3. DOOM after, as the memory/performance stress test, with sound explicitly optional.

