#!/usr/bin/env bash
# Builds one ready-to-flash image: official Raspberry Pi OS Lite (32-bit) plus this board.
# Needs Linux with curl, xz-utils, mtools and python3. No administrator rights.
#   card/build-image.sh [OUTPUT.img.xz] [LOCAL_BASE.img.xz]
# An OUTPUT that does not end in .xz is left uncompressed, which saves several minutes.
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/.." && pwd)
OUT=$(realpath -m "${1:-flight-board.img.xz}")
mkdir -p "$(dirname "$OUT")"
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT

if [ -n "${2:-}" ]; then
  cp "$2" "$WORK/base.img.xz"
else
  URL=$(curl -fsSIL -o /dev/null -w '%{url_effective}' https://downloads.raspberrypi.com/raspios_lite_armhf_latest)
  echo "Downloading $URL"
  curl -fL --retry 3 -o "$WORK/base.img.xz" "$URL"
  echo "$(curl -fsSL "$URL.sha256" | cut -d' ' -f1)  $WORK/base.img.xz" | sha256sum -c -
fi
xz -dc "$WORK/base.img.xz" > "$WORK/card.img"

# Where the boot drive starts, from the partition table.
START=$(python3 - "$WORK/card.img" <<'PY'
import struct, sys
head = open(sys.argv[1], "rb").read(512)
if head[510:] != b"\x55\xaa" or head[450] not in (0x0B, 0x0C, 0x0E):
    sys.exit("This does not look like a Raspberry Pi OS image.")
print(struct.unpack("<I", head[454:458])[0] * 512)
PY
)
DRIVE="$WORK/card.img@@$START"
export MTOOLS_SKIP_CHECK=1
mdir -b -i "$DRIVE" ::/ > "$WORK/files"
for F in user-data meta-data cmdline.txt; do
  grep -q "/$F\$" "$WORK/files" || { echo "The base image has no $F, so automatic setup would not run. Use Raspberry Pi OS from November 2025 or later."; exit 1; }
done
"$ROOT/card/make-kit.sh" "$WORK/kit"
mcopy -s -o -i "$DRIVE" "$WORK/kit/"* ::/
mdir -i "$DRIVE" ::/vendor-data ::/flight-board.txt ::/flight-board >/dev/null
case "$OUT" in
  *.xz) echo "Compressing"; xz -T0 -6 -c "$WORK/card.img" > "$OUT" ;;
  *) cp --sparse=always "$WORK/card.img" "$OUT" ;;   # quicker, for a card written straight away
esac
( cd "$(dirname "$OUT")" && sha256sum "$(basename "$OUT")" > "$(basename "$OUT").sha256" )
echo "Made $OUT"
