# Test fixtures

Small, deliberately boring files. Nothing here is music you would listen to —
every one exists to exercise a parser edge case.

## `audio/` — library and decoder fixtures

Needed for tier 0 (parsers, fuzz) and tier 2 (index build, playback):

| File | Exercises |
|---|---|
| `plain.mp3` | ID3v2.3 + MPEG-1 L3, the common case |
| `utf16.mp3` | ID3v2.3 with UTF-16 text frames and a `TXXX` frame |
| `id3v24.mp3` | ID3v2.4 with syncsafe frame sizes |
| `id3v1only.mp3` | no ID3v2 → ID3v1 fallback |
| `apic.jpg.mp3` | embedded cover art (APIC, 200 KB) |
| `album.m4a` | MP4 `ilst` atoms (`©nam`, `©ART`, `covr`) |
| `track.flac` | Vorbis comments + `METADATA_BLOCK_PICTURE` |
| `truncated.mp3` | half a frame — decoder must stop, not crash |
| `zerotag.mp3` | zero-length ID3 tag |
| `hugeapic.mp3` | 500 KB APIC — must not be loaded into DRAM |

Generate looping silence with a tag instead of committing real recordings:

```sh
ffmpeg -f lavfi -i anullsrc=r=44100:cl=stereo -t 5 -q:a 5 \
  -metadata title="Plain" -metadata artist="Fixture" plain.mp3
```

Keep the whole directory under a few hundred KB; it is mounted into the emulated
SD card on every nightly run.

## `wheel/` — clickwheel packet captures

One hex packet per line (`35020080`), straight from the P0 logic-analyser session
on a real 4G/5G wheel. `scroll.hex` and `click.hex` are the two the scenarios
use; more gestures (fast swipe, touch-down only, menu press) make better
regression vectors.

`ci/wheel/record_to_script.py --hex fixtures/wheel/scroll.hex --out /tmp/s.script`
turns a capture into emulator stimulus.
