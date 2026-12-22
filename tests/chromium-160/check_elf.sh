#!/usr/bin/env bash
# Link a minimal browser host against Chromium's actual chrome_elf import library.
set -euo pipefail
test "${MSYSTEM:-}" = UCRT64
src=$(realpath "${1:?Pass the prepared Chromium source directory}")
out=$(realpath "${2:?Pass the Chromium GN output directory}")
here=$(dirname "$(realpath "$0")")
stage=$(mktemp -d)
trap 'rm -rf -- "$stage"' EXIT
export PATH="$MINGW_PREFIX/bin:/usr/bin:$PATH"
mkdir "$stage/profile"
cp "$out/chrome_elf.dll" "$stage/"
cd "$stage"
g++ -std=c++23 -I"$src" "$here/elf-probe.cc" "$out/libchrome_elf.dll.a" -o chrome.exe
C160_BIN="$(cygpath -am "$MINGW_PREFIX/bin")" timeout 30 ./chrome.exe \
    --user-data-dir="$(cygpath -aw profile)"
