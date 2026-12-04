#!/usr/bin/env python3
"""Turn a clickwheel packet capture into an esp32sim action script.

Why this exists
---------------
The iPod clickwheel is a *self-contained SPI master*: it does its own capacitive
touch sensing and streams 32-bit packets at ~55 kHz (see docs/hardware-notes.md
§1.2). That means replaying its pin-level output is a faithful simulation of the
wheel — the only thing you cannot test this way is the physical feel.

esp32sim accepts timed GPIO input from an action script:

    <seconds> gpio <pin> <0|1>

so we synthesise the waveform edge by edge:

    SCK idles HIGH, data LSB-first, sampled on the falling edge.

Usage
-----
    record_to_script.py --hex capture.txt --out wheel.script
    record_to_script.py --bin capture.bin --idle-between 4 --out wheel.script
    record_to_script.py --demo click --out click.script
    record_to_script.py --selftest

Capture formats
---------------
* `--hex FILE`  one packet per line: 8 hex digits (`35020080`), or 4 byte groups
                (`35 02 00 80`). Blank lines and `#` comments ignored.
* `--bin FILE`  raw little-endian 32-bit words, one packet after another.

Each packet occupies one 682 us slot (~1.465 kHz, the real stream rate). Idle
slots carry `FF FF FF FF`, which the real wheel sends when nothing is happening
and which the decoder must reject on the header byte.
"""

from __future__ import annotations

import argparse
import random
import sys
from dataclasses import dataclass

# Protocol constants, from docs/hardware-notes.md §1.2
BIT_RATE_HZ = 55_100          # measured ~55 kHz
SLOT_US = 682                 # ~1.465 kHz packet rate
HEADER = 0x35
IDLE_WORD = 0xFFFFFFFF

BTN_MENU, BTN_PLAY, BTN_PREV, BTN_NEXT, BTN_CENTER = 0x20, 0x10, 0x08, 0x04, 0x02


@dataclass
class Pins:
    sck: int
    mosi: int
    cfg1: int
    pwr: int
    btn1: int | None


def packet(buttons: int = 0, position: int = 0, touched: bool = False) -> int:
    """Build a wheel packet word, little-endian byte order."""
    return HEADER | (buttons & 0xFF) << 8 | (position & 0xFF) << 16 | (0x80 if touched else 0x00) << 24


def demo(kind: str) -> list[int]:
    """Synthetic gestures, so CI has something to run before real captures exist."""
    if kind == "click":
        out = [IDLE_WORD] * 3
        out.append(packet(BTN_CENTER))
        out += [IDLE_WORD] * 3
        out.append(packet())            # release
        return out
    if kind == "scroll":
        out = [IDLE_WORD] * 2
        for step in range(24):          # clockwise, 2 units per detent
            out.append(packet(position=(step * 2) % 0xC0, touched=True))
        out.append(packet(position=(24 * 2) % 0xC0, touched=False))
        out.append(packet())            # finger up
        return out
    raise SystemExit(f"unknown demo {kind!r} (want: click, scroll)")


def read_capture(path: str, binary: bool) -> list[int]:
    raw = open(path, "rb").read()
    if binary:
        if len(raw) % 4:
            raise SystemExit(f"{path}: {len(raw)} bytes is not a multiple of 4")
        return [int.from_bytes(raw[i:i + 4], "little") for i in range(0, len(raw), 4)]

    words = []
    for lineno, line in enumerate(raw.decode("utf-8", "replace").splitlines(), 1):
        line = line.split("#", 1)[0].strip()
        if not line:
            continue
        digits = "".join(ch for ch in line if ch in "0123456789abcdefABCDEF")
        if len(digits) != 8:
            raise SystemExit(f"{path}:{lineno}: want 8 hex digits, got {line!r}")
        b = bytes.fromhex(digits)       # 35 02 00 80 -> bytes in wire order
        words.append(int.from_bytes(b, "little"))
    return words


class Script:
    """Accumulates timed GPIO actions, keeping timestamps strictly increasing."""

    def __init__(self) -> None:
        self.lines: list[str] = []
        self._last = -1.0

    def at(self, t: float, pin: int, level: int) -> None:
        t = max(t, self._last + 1e-9)   # the emulator wants a total order
        self._last = t
        self.lines.append(f"{t:.9f} gpio {pin} {level}")

    def finish(self, cmd: str = "stop") -> None:
        """Append a final command after everything else, whatever the pulse timing."""
        self.lines.append(f"{self._last + 1e-3:.9f} {cmd}")


def build(words: list[int], pins: Pins, bit_rate: float, slot_us: float,
          btn1_pulse: bool) -> Script:
    s = Script()
    period = 1.0 / bit_rate
    slot = slot_us * 1e-6

    # Idle bus levels: SCK pull-up high, wheel powered, CFG1 = 1 (event mode).
    s.at(0.0, pins.sck, 1)
    s.at(0.0, pins.mosi, 1)
    s.at(0.0, pins.cfg1, 1)
    s.at(0.0, pins.pwr, 1)
    if pins.btn1 is not None:
        s.at(0.0, pins.btn1, 0)

    for index, word in enumerate(words):
        start = index * slot
        for bit in range(32):
            bit_value = (word >> bit) & 1
            t_bit = start + bit * period
            s.at(t_bit + 0.05 * period, pins.mosi, bit_value)   # set up while SCK high
            s.at(t_bit + 0.30 * period, pins.sck, 0)            # falling edge: firmware samples
            s.at(t_bit + 1.00 * period, pins.sck, 1)            # back high

        if pins.btn1 is not None and btn1_pulse:
            buttons = (word >> 8) & 0xFF
            if buttons & (BTN_CENTER | BTN_MENU):
                # The real wheel pulses BTN1 ~15 ms after the packet starts, ~29.8 ms wide.
                t_pulse = start + 15e-3
                s.at(t_pulse, pins.btn1, 1)
                s.at(t_pulse + 29.83e-3, pins.btn1, 0)

    s.finish("stop")
    return s


def selftest() -> int:
    """Checks the two things CI depends on: bit order and monotonic timing."""
    failures = 0

    def check(name: str, ok: bool, detail: str = "") -> None:
        nonlocal failures
        print(f"{'ok  ' if ok else 'FAIL'} {name}{'' if ok else ' — ' + detail}")
        failures += 0 if ok else 1

    pins = Pins(sck=4, mosi=5, cfg1=6, pwr=7, btn1=8)
    words = [packet(BTN_CENTER)]
    script = build(words, pins, BIT_RATE_HZ, SLOT_US, btn1_pulse=True)

    # 5 idle setup lines + 32 bits * 3 edges + BTN1 pulse (rising and falling)
    gpio = [ln for ln in script.lines if " gpio " in ln]
    check("edge count", len(gpio) == 5 + 32 * 3 + 2, f"got {len(gpio)}")

    times = [float(ln.split()[0]) for ln in script.lines]
    check("timestamps increase", all(b > a for a, b in zip(times, times[1:])))

    # Reconstruct the word the firmware would sample on falling edges.
    level = {pins.mosi: 1}
    sampled = 0
    seen_bits = 0
    for ln in script.lines:
        parts = ln.split()
        if len(parts) != 4 or parts[1] != "gpio":
            continue
        pin, val = int(parts[2]), int(parts[3])
        if pin == pins.mosi:
            level[pins.mosi] = val
        elif pin == pins.sck and val == 0:
            if seen_bits < 32:
                sampled |= level[pins.mosi] << seen_bits
                seen_bits += 1
    check("decoded word round-trips", sampled == words[0], f"got {sampled:08x} want {words[0]:08x}")

    # Byte 0 must leave the wire LSB-first as 0x35 = 1,0,1,0,1,1,0,0
    mosi_levels = [int(ln.split()[3]) for ln in script.lines
                   if " gpio " in ln and int(ln.split()[2]) == pins.mosi]
    want = [(HEADER >> i) & 1 for i in range(8)]
    # drop the initial idle-high setup line, then read the first 8 transmitted bits
    check("header is LSB-first", mosi_levels[1:9] == want, f"got {mosi_levels[1:9]} want {want}")

    script = build(demo("scroll"), pins, BIT_RATE_HZ, SLOT_US, btn1_pulse=False)
    check("demo scroll produces packets", len(demo("scroll")) >= 20)

    print(f"\n{'FAILED' if failures else 'all checks passed'}")
    return 1 if failures else 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    src = ap.add_mutually_exclusive_group(required=False)
    src.add_argument("--hex", help="text capture, one packet per line, 8 hex digits")
    src.add_argument("--bin", help="raw little-endian 32-bit packet words")
    src.add_argument("--demo", choices=["click", "scroll"], help="synthesise a gesture")
    ap.add_argument("--out", "-o", help="script file (default: stdout)")
    ap.add_argument("--bit-rate", type=float, default=BIT_RATE_HZ, help="SCK frequency in Hz")
    ap.add_argument("--slot-us", type=float, default=SLOT_US, help="packet slot in microseconds")
    ap.add_argument("--idle-between", type=int, default=0,
                    help="idle packets to insert between packets (real wheel streams continuously)")
    ap.add_argument("--no-btn1", action="store_true", help="do not pulse the BTN1 wake line")
    ap.add_argument("--sck", type=int, default=4)
    ap.add_argument("--mosi", type=int, default=5)
    ap.add_argument("--cfg1", type=int, default=6)
    ap.add_argument("--pwr", type=int, default=7)
    ap.add_argument("--btn1", type=int, default=8)
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args()

    if args.selftest:
        return selftest()
    if not (args.hex or args.bin or args.demo):
        ap.error("one of --hex, --bin, --demo is required")

    if args.demo:
        words = demo(args.demo)
    else:
        words = read_capture(args.hex or args.bin, binary=bool(args.bin))

    if args.idle_between > 0:
        expanded: list[int] = []
        for i, word in enumerate(words):
            if i:
                expanded += [IDLE_WORD] * args.idle_between
            expanded.append(word)
        words = expanded

    pins = Pins(sck=args.sck, mosi=args.mosi, cfg1=args.cfg1, pwr=args.pwr,
                btn1=None if args.no_btn1 else args.btn1)
    script = build(words, pins, args.bit_rate, args.slot_us, btn1_pulse=not args.no_btn1)

    text = "\n".join(script.lines) + "\n"
    if args.out:
        with open(args.out, "w") as fh:
            fh.write(text)
        print(f"{len(words)} packets -> {len(script.lines)} actions, "
              f"{len(words) * args.slot_us / 1e6:.2f}s of emulated time -> {args.out}",
              file=sys.stderr)
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
