#!/usr/bin/env bash
# Build a deterministic FAT32 "SD card" image for the emulator.
#
#   ci/sdcard/mkfixture.sh build/fixture.img [SIZE_MB] [SRC_DIR]
#
# A superfloppy (no partition table, FAT at LBA 0) is used because esp32sim's
# host mounts "an MBR's partition or from LBA 0", and it keeps the image small.
# Same inputs -> same image, so the emulator run is reproducible.
set -euo pipefail

IMG=${1:-build/fixture.img}
SIZE_MB=${2:-16}
SRC=${3:-fixtures/audio}

for tool in dd mkfs.vfat mcopy; do
  command -v "$tool" >/dev/null || { echo "missing $tool (apt-get install dosfstools mtools)" >&2; exit 2; }
done

mkdir -p "$(dirname "$IMG")"
rm -f "$IMG"
dd if=/dev/zero of="$IMG" bs=1M count="$SIZE_MB" status=none
mkfs.vfat -F 32 -n IPOD -i 1a2b3c4d "$IMG" >/dev/null

if [ -d "$SRC" ] && [ -n "$(ls -A "$SRC" 2>/dev/null)" ]; then
  MTOOLS_SKIP_CHECK=1 mcopy -i "$IMG" -s -m "$SRC"/* ::/
  echo "$(find "$SRC" -type f | wc -l) files -> $IMG ($SIZE_MB MB)"
else
  echo "warning: no fixtures in $SRC, image is empty" >&2
fi

sha256sum "$IMG"
