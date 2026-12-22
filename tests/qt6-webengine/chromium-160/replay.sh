#!/usr/bin/env bash
# Replay the Qt source stages from a makepkg SRCDEST on a Linux host.
set -eo pipefail
here=$(dirname "$(realpath "$0")")
repo=$(realpath "$here/../../..")
cache=$(realpath "${1:?Pass the makepkg source cache}")
work=$(realpath -m "${2:?Pass a new work directory}")
mkdir "$work"
cd "$work"

verified_source() {
    local file=${source[$1]%%::*}
    file=${file##*/}
    printf '%s  %s\n' "${sha256sums[$1]}" "$cache/$file" | sha256sum -c - >&2
    printf '%s\n' "$cache/$file"
}

source "$repo/mingw-w64-chromium-base-c160/prepare.sh"
source "$repo/mingw-w64-chromium-base-c160/PKGBUILD"
crubit=$(verified_source 1)
bsdtar -xf "$crubit"
support="$work/crubit-$_crubit"
source "$here/PKGBUILD"
archive=$(verified_source 0)
qt=$(verified_source 3)
bsdtar -xf "$qt"
for idx in "${!source[@]}"; do
    case "${source[idx]}" in
        qt152-*|https://github.com/qt/qtwebengine-chromium/commit/*.patch)
            input=$(verified_source "$idx")
            cp "$input" .
            ;;
    esac
done
_qt_additions
tree="$work/$_qt/src/3rdparty/chromium"
chromium_extract "$archive" "$tree"
chromium_patch "$tree"
GIT_CEILING_DIRECTORIES="$work" bash "$here/core-graph.sh" "$_qt" qt-additions "$tree"
patch --binary --batch -s -F0 -Np1 -d "$_qt" -i "$here/0004-qt-cmake.patch"
chromium_unbundle "$tree" "$support" "$repo/mingw-w64-v8-c160"
test ! -e "$tree/v8/include/v8.h"
test -s "$tree/qtcore/BUILD.gn"
test -s "$tree/services/network/public/mojom/qt_cookie_filter.mojom"
cmp "$tree/v8/system_v8/verify_sdk.py" "$repo/mingw-w64-v8-c160/verify_sdk.py"
echo "PASS shared Chromium source, Qt adapters and unbundling"
