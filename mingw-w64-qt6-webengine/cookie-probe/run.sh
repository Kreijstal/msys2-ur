#!/usr/bin/env bash
# Run in the same Linux tree as the other Qt control tests.
set -eo pipefail
probe=$(dirname "$(realpath "$0")")
cd "${1:?Pass the patched Chromium 160 tree}"
test -f services/network/public/mojom/qt_cookie_filter.mojom
mkdir -p qt_cookie_probe
cp "$probe"/{BUILD.gn,cookie.cc} qt_cookie_probe/
out=${OUT_DIR:-$PWD/out/qt-cookie}
mkdir -p "$out"
cp "$probe/../url-probe/args.gn" "$out/"
buildtools/linux64/gn gen "$out" --root-target=//qt_cookie_probe --script-executable=/usr/bin/python3
ninja -C "$out" -j"${JOBS:-3}" qt_cookie_probe
python3 -B "$probe/run.py" "$out/qt_cookie_probe"
