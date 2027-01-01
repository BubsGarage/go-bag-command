#!/bin/bash
# Makes win/bin/sonde/*.exe, the weather balloon decoders, on Linux. Needs: sudo apt install gcc-mingw-w64-x86-64 unzip
# They are RS by rs1729 (github.com/rs1729/RS, GPL-3.0), unchanged, at commit a22dac05483e2375eb7713650472a7de0f7d0ab2.
# win/bin/sonde-src.zip is the complete source they are built from. The ones included were made with gcc 13.
set -e
HERE="$(cd "$(dirname "$0")" && pwd)"; T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT
unzip -q "$HERE/bin/sonde-src.zip" -d "$T"; cd "$T/RS"; mkdir -p "$HERE/bin/sonde"
CC="x86_64-w64-mingw32-gcc -s -static -Wl,--no-insert-timestamp -w -DCYGWIN -include io.h -include fcntl.h -D__USE_MINGW_ANSI_STDIO=1"     # CYGWIN: reads the samples as plain bytes
for p in rs41mod dfm09mod m10m20mod lms6Xmod imet54mod meisei100mod mp3h1mod mts01mod cf06ht03mod; do
  $CC -O3 -I demod/mod -o "$HERE/bin/sonde/$p.exe" demod/mod/$p.c demod/mod/demod_mod.c demod/mod/bch_ecc_mod.c -lm
done
$CC -O2 -o "$HERE/bin/sonde/dft_detect.exe" scan/dft_detect.c -lm
$CC -O2 -o "$HERE/bin/sonde/imet4iq.exe" imet/imet4iq.c -lm
sha256sum "$HERE"/bin/sonde/*.exe
