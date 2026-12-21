#!/usr/bin/env bash
# Run in a disposable Chromium lite extraction. The script patches that tree.
set -euo pipefail

probe=$(dirname "$(realpath "$0")")
qt=$(realpath "${1:?Pass the pristine Qt WebEngine source directory}")
cd "${2:?Pass a disposable Chromium 160 lite source directory}"
test "$(paste -sd. chrome/VERSION | sed -E 's/[A-Z]+=//g')" = 160.0.8195.45
test ! -e qt_url_probe && test ! -e url/url_util_qt.h || {
    echo 'Start with an unpatched Chromium tree.' >&2
    exit 1
}
# Windows consumes the same base SDK as the Chromium and Electron ports.
# Linux remains the control test for custom URL schemes.
if [[ ${MSYSTEM:-} == UCRT64 ]]; then
    source "${MINGW_PREFIX}/share/chromium-base-c160/integration/prepare.sh"
    chromium_patch "$PWD"
fi
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT

source "$probe/../url-patches.sh"
qt_url_patches "$tmp"

mkdir -p "$tmp/src/core/api" qt_url_probe
cp "$qt"/src/core/api/qwebengineurlscheme.cpp "$tmp/src/core/api/"
git -C "$tmp" apply --include=src/core/api/qwebengineurlscheme.cpp \
    "$probe/../0001-adapt-core-apis.patch"
cp "$tmp"/src/core/api/qwebengineurlscheme.cpp "$qt"/src/core/api/qwebengineurlscheme.h \
    "$probe"/{BUILD.gn,main.cc} qt_url_probe/
read -ra flags <<<"$(pkg-config --cflags Qt6Core)"
"$(pkg-config --variable=libexecdir Qt6Core)/moc" "${flags[@]}" \
    qt_url_probe/qwebengineurlscheme.h -o qt_url_probe/moc_qwebengineurlscheme.cpp

if [[ ${MSYSTEM:-} == UCRT64 ]]; then
    chromium_unbundle "$PWD" "${_chromium_integration}/crubit" \
        "$(cygpath -m "${MINGW_PREFIX}/share/v8-c160/integration")"
    install -Dm755 "${MINGW_PREFIX}/bin/node.exe" third_party/node/win/node.exe
    chromium_build "$PWD" "$PWD/out/qt" qtwebengine qt_url_probe
    out/qt/qt_url_probe.exe
    exit 0
fi

python3 tools/clang/scripts/update.py
python3 tools/rust/update_rust.py
mkdir -p out/qt
cp "$probe/args.gn" out/qt/
buildtools/linux64/gn gen out/qt --root-target=//qt_url_probe --script-executable=/usr/bin/python3
ninja -C out/qt -j"${JOBS:-3}" qt_url_probe
out/qt/qt_url_probe
