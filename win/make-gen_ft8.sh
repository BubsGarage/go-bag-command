#!/bin/bash
# Makes win/bin/gen_ft8.exe from ft8_lib (github.com/kgoba/ft8_lib, MIT licence) on Linux. Needs: sudo apt install gcc-mingw-w64-x86-64
# The same compiler version gives exactly the same file. The one included was made with gcc 13.2.
set -e
COMMIT=9fec6ca39886edbf96f4f5e71edc76da5074e871
HERE="$(cd "$(dirname "$0")" && pwd)"; T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT
curl -fsSL "https://github.com/kgoba/ft8_lib/archive/$COMMIT.tar.gz" | tar -xz -C "$T"
cd "$T"/ft8_lib-*
echo 'char*__cdecl stpcpy(char*,const char*);' > shim.h
mkdir -p "$HERE/bin"
x86_64-w64-mingw32-gcc -O2 -s -static -Wl,--no-insert-timestamp -std=gnu11 -include string.h -include shim.h -D__USE_MINGW_ANSI_STDIO=1 -I. \
  -o "$HERE/bin/gen_ft8.exe" demo/gen_ft8.c ft8/*.c common/*.c fft/*.c -lm
sha256sum "$HERE/bin/gen_ft8.exe"
