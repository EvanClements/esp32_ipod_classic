# CI tooling

Design, limits and rationale: [`../docs/ci.md`](../docs/ci.md).

| Path | What |
|---|---|
| `run_sim.py` | tier 2 driver: boots the real image in esp32sim, asserts console markers, writes `build/sim-logs/` |
| `wheel/record_to_script.py` | clickwheel packet capture → esp32sim action script (synthesises SCK/MOSI edge by edge). `--selftest` verifies bit order and timing |
| `sdcard/mkfixture.sh` | reproducible FAT32 "SD card" image from `fixtures/audio/` |
| `usb/host-*.txt` | scripted USB hosts: MSC mount + read, UAC/composite enumeration |
| `check_size.py`, `size_budget.json` | RAM/flash gate from the linked ELF |

Quick check that the tooling itself still works:

```sh
python3 ci/wheel/record_to_script.py --selftest
python3 ci/run_sim.py --list
python3 ci/run_sim.py --only boot --dry-run
```
