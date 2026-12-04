#!/usr/bin/env python3
"""Run the firmware in esp32sim and assert on what it says.

This is the emulated tier of CI (docs/ci.md). It boots the *real* S3 binary
through the mask ROM and bootloader, with a simulated SD card, a simulated USB
host and a pin-level clickwheel stimulus, then checks the console for a marker.

Every scenario also fails on panic-shaped output, so a crash is never mistaken
for a pass.

Usage
-----
    python3 ci/run_sim.py --list
    python3 ci/run_sim.py --sim ~/esp32sim/esp32sim --flash build/merged-binary.bin
    python3 ci/run_sim.py --only wheel --only usb-msc
    python3 ci/run_sim.py --wheel-capture fixtures/wheel/scroll.hex

Pin numbers below are the *sim board variant's* map (CONFIG_BOARD_SIM). They
must match bsp/boards/sim/include/board_pins.h — this file and that header are
the one place the CI wiring lives.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

# --- sim board map (keep in sync with bsp/boards/sim/include/board_pins.h) ----
SCK, MOSI, CFG1, WHEEL_PWR, BTN1 = 4, 5, 6, 7, 8
# LCD pins, passed to esp32sim as SCLK:MOSI:CS:DC:panel
LCD_SCLK, LCD_MOSI, LCD_CS, LCD_DC = 12, 13, 14, 15

PANIC_MARKERS = (
    "Guru Meditation",
    "assert failed",
    "abort() was called",
    "Backtrace:",
    "Stack canary watchpoint triggered",
    "CORRUPT HEAP",
)


def scenarios(sd: Path, wheel_script: Path | None) -> dict[str, dict]:
    """name -> {expect, max_seconds, args}. `expect` is the console marker."""
    common = ["--board", "custom", "--device", f"{LCD_SCLK}:{LCD_MOSI}:{LCD_CS}:{LCD_DC}:ili9341"]
    wheel = ["--script", str(wheel_script)] if wheel_script else []
    return {
        # Boots, initialises the panel, mounts an empty card, idles.
        "boot": dict(expect="BOOT_OK", max_seconds=10, args=common),
        # Pin-level wheel stimulus -> ISR -> decoder -> menu state change.
        "wheel": dict(expect="WHEEL_OK", max_seconds=15, args=common + wheel, needs_wheel=True),
        # Real FAT volume with tagged files -> library index built under budget.
        "library": dict(expect="INDEX_OK", max_seconds=30, args=common + ["--sd", str(sd)], needs_sd=True),
        # USB host mounts the volume and reads the card.
        "usb-msc": dict(expect="USB_OK", max_seconds=25, needs_sd=True,
                        args=common + ["--sd", str(sd), "--usb-host", "ci/usb/host-msc.txt"]),
        # Composite descriptors enumerate: the UAC half is what risk #2 is about.
        "uac": dict(expect="UAC_OK", max_seconds=20,
                    args=common + ["--usb-host", "ci/usb/host-uac.txt"]),
    }


def build_wheel_script(capture: Path | None, out: Path) -> None:
    """Generate the esp32sim action script from a capture, or a synthetic gesture."""
    cmd = [sys.executable, "ci/wheel/record_to_script.py", "-o", str(out),
           "--sck", str(SCK), "--mosi", str(MOSI), "--cfg1", str(CFG1),
           "--pwr", str(WHEEL_PWR), "--btn1", str(BTN1), "--idle-between", "2"]
    if capture:
        cmd += ["--bin", str(capture)] if capture.suffix == ".bin" else ["--hex", str(capture)]
    else:
        # No P0 capture yet: a synthetic scroll still exercises ISR -> decoder -> UI.
        cmd += ["--demo", "scroll"]
    subprocess.run(cmd, check=True)


def run(name: str, spec: dict, sim: Path, flash: Path, logdir: Path, dry: bool) -> tuple[bool, str]:
    log = logdir / f"{name}.log"
    argv = [
        str(sim), "--chip", "s3", "--flash-image", str(flash),
        "--console", "uart0", "--exit-on", spec["expect"],
        "--max-seconds", str(spec["max_seconds"]), "--timeout", "300s",
        "--buslog", str(logdir / f"{name}.buslog"),
        "--coverage-file", str(logdir / f"{name}.coverage"),
    ] + spec["args"]

    if dry:
        print(" ".join(argv))
        return True, "dry-run"

    print(f"\n=== {name}: expecting {spec['expect']!r} ===", flush=True)
    try:
        proc = subprocess.run(argv, capture_output=True, text=True, timeout=600)
    except subprocess.TimeoutExpired:
        log.write_text("harness timeout (600s)\n")
        return False, "harness timeout"

    output = proc.stdout + proc.stderr
    log.write_text(output)
    print(output, end="" if output.endswith("\n") else "\n")

    if proc.returncode == 124:
        return False, "emulator wall-clock timeout — the marker never appeared"
    if proc.returncode != 0:
        return False, f"exit {proc.returncode}"
    hits = [m for m in PANIC_MARKERS if m in output]
    if hits:
        return False, f"panic marker in output: {hits[0]}"
    return True, "ok"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--sim", default=os.environ.get("ESP32SIM", "esp32sim"), help="esp32sim binary")
    ap.add_argument("--flash", default="build/merged-binary.bin", help="merged flash image")
    ap.add_argument("--sd", default="build/fixture.img", help="FAT image for the SD card")
    ap.add_argument("--wheel-capture", default=None, help="clickwheel packet capture (.hex or .bin)")
    ap.add_argument("--only", action="append", default=[], help="run these scenarios only")
    ap.add_argument("--list", action="store_true", help="list scenarios")
    ap.add_argument("--logs", default="build/sim-logs", help="where artifacts go")
    ap.add_argument("--dry-run", action="store_true", help="print commands, run nothing")
    args = ap.parse_args()

    sd = Path(args.sd)
    logdir = Path(args.logs)
    wheel_script = logdir / "wheel.script"

    table = scenarios(sd, wheel_script)
    if args.list:
        for name, spec in table.items():
            print(f"{name:10s} expect={spec['expect']:10s} max_seconds={spec['max_seconds']}")
        return 0

    logdir.mkdir(parents=True, exist_ok=True)
    build_wheel_script(Path(args.wheel_capture) if args.wheel_capture else None, wheel_script)

    sel = args.only or list(table)
    missing = [n for n in sel if n not in table]
    if missing:
        print(f"unknown scenario(s): {', '.join(missing)}", file=sys.stderr)
        return 2

    logdir.mkdir(parents=True, exist_ok=True)
    if not args.dry_run:
        flash = Path(args.flash)
        if not flash.is_file():
            print(f"missing flash image {flash} — build the sim variant first "
                  f"(`idf.py build && idf.py merge-bin`)", file=sys.stderr)
            return 2
        sim = Path(args.sim)
        if not (sim.is_file() or shutil.which(args.sim)):
            print(f"esp32sim not found: {sim}", file=sys.stderr)
            return 2

    if any(table[n].get("needs_wheel") for n in sel):
        build_wheel_script(Path(args.wheel_capture) if args.wheel_capture else None, wheel_script)

    results = []
    for name in sel:
        spec = table[name]
        if spec.get("needs_sd") and not args.dry_run and not sd.is_file():
            results.append((name, False, f"missing SD image {sd} (run ci/sdcard/mkfixture.sh)"))
            continue
        ok, why = run(name, spec, Path(args.sim), Path(args.flash), logdir, args.dry_run)
        results.append((name, ok, why))

    print("\n=== summary ===")
    for name, ok, why in results:
        print(f"{'PASS' if ok else 'FAIL'}  {name:10s} {why}")
    failed = [n for n, ok, _ in results if not ok]
    if failed:
        print(f"\n{len(failed)} scenario(s) failed; logs in {logdir}/", file=sys.stderr)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
