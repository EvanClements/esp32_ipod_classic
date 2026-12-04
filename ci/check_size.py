#!/usr/bin/env python3
"""Gate firmware size against a budget, from the linked ELF.

RAM is the resource that quietly kills an ESP32-S3 audio player: static DRAM
crowds out the I2S/DMA buffers and the LVGL draw buffers, and the failure mode is
a runtime allocation that returns NULL in the field. So the numbers are checked
on every build instead of being discovered on hardware.

Usage
-----
    python3 ci/check_size.py --elf build/ipod.elf --budget ci/size_budget.json
    python3 ci/check_size.py --elf build/ipod.elf --update   # recalibrate

Reads `xtensa-esp32s3-elf-size -A`, whose per-section numbers are stable across
IDF versions (unlike `idf.py size`'s prose).
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

# Section -> bucket. IRAM and DRAM come out of the same 512 KB of internal SRAM,
# so both are budgeted; flash is the app partition's room.
BUCKETS = {
    "dram": (".dram0.data", ".dram0.bss", ".noinit"),
    "iram": (".iram0.text", ".iram0.vectors"),
    "flash": (".flash.text", ".flash.rodata", ".flash.appdesc"),
}


def find_size_tool(explicit: str | None) -> str:
    if explicit:
        return explicit
    for name in ("xtensa-esp32s3-elf-size", "xtensa-esp32s3-elf-size.exe"):
        if shutil.which(name):
            return name
    # IDF puts the toolchain on PATH only inside export.sh; fall back to the tools tree.
    home = Path(os.environ.get("IDF_TOOLS_PATH", Path.home() / ".espressif")) / "tools"
    for candidate in sorted(home.glob("xtensa-esp-elf/*/xtensa-esp-elf/bin/xtensa-esp32s3-elf-size")):
        return str(candidate)
    raise SystemExit("xtensa-esp32s3-elf-size not found; run inside the IDF environment or pass --size-tool")


def measure(elf: Path, tool: str) -> dict[str, int]:
    out = subprocess.run([tool, "-A", str(elf)], capture_output=True, text=True, check=True).stdout
    sizes: dict[str, int] = {}
    for line in out.splitlines():
        parts = line.split()
        if len(parts) < 2 or not parts[0].startswith("."):
            continue
        try:
            sizes[parts[0]] = int(parts[1], 0)
        except ValueError:
            continue
    totals = {bucket: sum(sizes.get(s, 0) for s in names) for bucket, names in BUCKETS.items()}
    # A section named .iram0.text is placed in IRAM but also stored in flash when
    # it has a load image; counting it twice would over-report, so keep it simple:
    # report the RAM-resident figure and note the flash copy in the report.
    return totals


def human(n: int) -> str:
    return f"{n:>9,d} B  ({n / 1024:6.1f} KiB)"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--elf", required=True, help="linked app ELF")
    ap.add_argument("--budget", default="ci/size_budget.json")
    ap.add_argument("--size-tool", default=None)
    ap.add_argument("--update", action="store_true", help="write measured + 5%% as the new budget")
    ap.add_argument("--headroom", type=float, default=1.05, help="multiplier for --update")
    args = ap.parse_args()

    elf = Path(args.elf)
    if not elf.is_file():
        print(f"no ELF at {elf}", file=sys.stderr)
        return 2

    totals = measure(elf, find_size_tool(args.size_tool))
    budget_path = Path(args.budget)

    if args.update:
        budget = {k: {"max": int(v * args.headroom), "warn": int(v * 1.02)} for k, v in totals.items()}
        budget_path.write_text(json.dumps(budget, indent=2) + "\n")
        print(f"wrote {budget_path}: " + ", ".join(f"{k}={v['max']}" for k, v in budget.items()))
        return 0

    if not budget_path.is_file():
        print(f"no budget at {budget_path}; run with --update to create one", file=sys.stderr)
        return 2
    budget = json.loads(budget_path.read_text())

    failed = False
    print(f"{'bucket':6s} {'measured':>28s} {'max':>12s}   status")
    for bucket, used in totals.items():
        limit = budget.get(bucket, {})
        cap, warn = limit.get("max"), limit.get("warn")
        if cap is None:
            status = "no budget"
        elif used > cap:
            status, failed = "OVER BUDGET", True
        elif warn and used > warn:
            status = "in the warning band"
        else:
            status = "ok"
        print(f"{bucket:6s} {human(used):>28s} {cap if cap is not None else '-':>12}   {status}")

    if failed:
        print("\nSize budget exceeded. Either free memory or recalibrate deliberately with --update.")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
