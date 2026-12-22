#!/usr/bin/env bash
# Run after core-graph.sh in a Chromium 160 tree with the Qt additions.
set -eo pipefail
probe=$(dirname "$(realpath "$0")")
cd "${1:?Pass Chromium source with the Qt additions}"
test -f qtwebengine/browser/qtwebchannel.mojom
mkdir -p qt_mojo_probe
cp "$probe"/{BUILD.gn,mojo.cc} qt_mojo_probe/
out=${OUT_DIR:-$PWD/out/qt-mojo}
mkdir -p "$out"
if [[ ${MSYSTEM:-} == UCRT64 ]]; then
    cp "$probe/../loaded_dll.h" qt_mojo_probe/
    source "${MINGW_PREFIX}/share/chromium-base-c160/integration/prepare.sh"
    chromium_build "$PWD" "$out" qtwebengine qt_mojo_probe
else
    cp "$probe/../url-probe/args.gn" "$out/"
    buildtools/linux64/gn gen "$out" --root-target=//qt_mojo_probe --script-executable=/usr/bin/python3
    ninja -C "$out" -j"${JOBS:-3}" qt_mojo_probe
fi
ninja -C "$out" -j"${JOBS:-3}" \
    gen/qtwebengine/browser/{qtwebchannel,qtwebenginepage,extensions/webui/extensions_ui_qt}.mojom.h \
    gen/qtwebengine/common/{plugin,renderer_configuration,media/webrtc_logging}.mojom.h \
    gen/qtwebengine/userscript/userscript.mojom.h
if [[ ${MSYSTEM:-} == UCRT64 ]]; then
    bash "$probe/../run-installed.sh" "$out/qt_mojo_probe.exe"
else
    timeout 30 "$out/qt_mojo_probe"
fi
