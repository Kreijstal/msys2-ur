#!/usr/bin/env bash
# GN stages DLLs beside build tools. Launch the test as a packaged consumer
# with only its executable present, so those copies cannot hide missing DLLs.
set -euo pipefail
test "${MSYSTEM:-}" = UCRT64
file=$(realpath "${1:?Pass the probe executable}")
test -s "$file"
stage=$(mktemp -d)
trap 'rm -rf -- "$stage"' EXIT
export QT_PROBE_DLL_DIR
QT_PROBE_DLL_DIR=$(cygpath -am "$MINGW_PREFIX/bin")
export PATH="$MINGW_PREFIX/bin:/usr/bin:$PATH"
cp "$file" "$stage/"
cd "$stage"
timeout 30 "./${file##*/}"
