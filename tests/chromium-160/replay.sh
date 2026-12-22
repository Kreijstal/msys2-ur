#!/usr/bin/env bash
# Replay the source stages from a makepkg SRCDEST on a Linux build host.
set -eo pipefail
repo=$(realpath "$(dirname "$0")/../..")
cache=$(realpath "${1:?Pass the directory of source archives}")
srcdir=$(realpath -m "${2:?Pass a new work directory}")
mkdir "$srcdir"
cd "$srcdir"

archive() {
    local file=${source[$1]%%::*}
    file=${file##*/}
    printf '%s  %s\n' "${sha256sums[$1]}" "$cache/$file" | sha256sum -c - >&2
    printf '%s\n' "$cache/$file"
}

source "$repo/mingw-w64-chromium-base-c160/PKGBUILD"
source "$repo/mingw-w64-chromium-base-c160/prepare.sh"
crubit=$(archive 1)
bsdtar -xf "$crubit"
support=$srcdir/crubit-${_crubit}
source "$repo/tests/chromium-160/electron/PKGBUILD"
for idx in 3 4 5; do
    file=$(archive "$idx")
    bsdtar -xf "$file"
done
cp "$repo"/tests/chromium-160/electron/{patches.py,*.patch,node-probe.cc,addon.c} .
file=$(archive 0)
chromium_extract "$file" "$_src"
chromium_patch "$_src"
_electron_sources
chromium_unbundle "$_src" "$support" "$repo/mingw-w64-v8-c160"
cd "$_src"
test ! -e v8/include/v8.h
test ! -e third_party/electron_node/deps/v8/include
test -s v8/include/js_protocol.pdl
grep -Fq "../../../../v8/include/js_protocol.pdl" third_party/electron_node/src/inspector/node_protocol_config.json
if grep -Fq "shell/renderer/electron_smooth_round_rect.cc" electron/filenames.gni; then
    echo "Electron duplicates Blink smooth rectangle implementation" >&2
    exit 1
fi
test -s third_party/electron_node/deps/v8/tools/tickprocessor.mjs
if grep -Eq 'AppendSwitch\(("no-sandbox"|[^)]*kNoSandbox)\)' electron/shell/app/electron_main_win.cc; then
    echo "The Windows launcher must preserve Electron's sandbox selection" >&2
    exit 1
fi
cmp v8/system_v8/verify_sdk.py "$repo/mingw-w64-v8-c160/verify_sdk.py"
echo "PASS shared Chromium source, Electron, Node and unbundling"
