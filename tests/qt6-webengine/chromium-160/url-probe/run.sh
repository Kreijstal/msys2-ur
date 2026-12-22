#!/usr/bin/env bash
# Run in a disposable extraction, or reuse the trees from the Qt core build.
set -euo pipefail

probe=$(dirname "$(realpath "$0")")
prepared=false
if [[ ${1:-} == --prepared ]]; then
    prepared=true
    shift
fi
qt=$(realpath "${1:?Pass the Qt WebEngine source directory}")
cd "${2:?Pass a disposable Chromium 160 lite source directory}"
test "$(paste -sd. chrome/VERSION | sed -E 's/[A-Z]+=//g')" = 160.0.8195.45
out=${OUT_DIR:-$PWD/out/qt}
mkdir -p "$out"
# Windows consumes the same base SDK as the Chromium and Electron ports.
# Linux remains the control test for custom URL schemes.
if [[ ${MSYSTEM:-} == UCRT64 ]]; then
    source "${MINGW_PREFIX}/share/chromium-base-c160/integration/prepare.sh"
fi
if $prepared; then
    test -s url/url_util_qt.h
    api="$qt/src/core/api"
    if [[ ${MSYSTEM:-} == UCRT64 ]]; then
        qtbuild=${QT_BUILD_DIR:?Set QT_BUILD_DIR to the configured qt-build directory}
        test -f "$qtbuild/include/QtWebEngineCore/qtwebenginecoreexports.h"
        export QT_PROBE_BUILD_INCLUDE
        QT_PROBE_BUILD_INCLUDE=$(cygpath -am "$qtbuild/include")
    fi
else
    test ! -e qt_url_probe && test ! -e url/url_util_qt.h || {
        echo 'Start with an unpatched Chromium tree or use --prepared.' >&2
        exit 1
    }
    if [[ ${MSYSTEM:-} == UCRT64 ]]; then
        chromium_patch "$PWD"
    fi
    tmp=$(mktemp -d)
    trap 'rm -rf "$tmp"' EXIT
    source "$probe/../url-patches.sh"
    qt_url_patches "$tmp"
    api="$tmp/src/core/api"
    mkdir -p "$api"
    cp "$qt"/src/core/api/qwebengineurlscheme.cpp "$api/"
    git -C "$tmp" apply --include=src/core/api/qwebengineurlscheme.cpp \
        "$probe/../0001-adapt-core-apis.patch"
fi
mkdir -p qt_url_probe
cp "$api"/qwebengineurlscheme.cpp "$qt"/src/core/api/qwebengineurlscheme.h \
    "$probe"/{BUILD.gn,main.cc} qt_url_probe/
read -ra flags <<<"$(pkg-config --cflags Qt6Core)"
"$(pkg-config --variable=libexecdir Qt6Core)/moc" "${flags[@]}" \
    qt_url_probe/qwebengineurlscheme.h -o qt_url_probe/moc_qwebengineurlscheme.cpp

if [[ ${MSYSTEM:-} == UCRT64 ]]; then
    cp "$probe/../loaded_dll.h" qt_url_probe/
    if ! $prepared; then
        chromium_unbundle "$PWD" "${_chromium_integration}/crubit" \
            "$(cygpath -m "${MINGW_PREFIX}/share/v8-c160/integration")"
        install -Dm755 "${MINGW_PREFIX}/bin/node.exe" third_party/node/win/node.exe
    fi
    chromium_build "$PWD" "$out" qtwebengine qt_url_probe
    bash "$probe/../run-installed.sh" "$out/qt_url_probe.exe"
    exit 0
fi

if ! $prepared; then
    python3 tools/clang/scripts/update.py
    python3 tools/rust/update_rust.py
fi
cp "$probe/args.gn" "$out/"
buildtools/linux64/gn gen "$out" --root-target=//qt_url_probe --script-executable=/usr/bin/python3
ninja -C "$out" -j"${JOBS:-3}" qt_url_probe
"$out/qt_url_probe"
