#!/usr/bin/env bash
# Test input, URL schemes, the PDF viewer and WebGL with the installed package.
# Run in the UCRT64 shell of a Windows desktop session.
set -eo pipefail
test "${MSYSTEM:-}" = UCRT64
here=$(dirname "$(realpath "$0")")
cd "${1:?Pass a scratch directory}"
modules=(Qt6Test Qt6Widgets Qt6WebChannel Qt6Quick Qt6Positioning Qt6WebEngineWidgets)
tools=$(pkg-config --variable=libexecdir Qt6Core)
cp "$here"/{engineprobe.cpp,engineprobe.qrc,probe.html} .
"$tools/moc" engineprobe.cpp -o engineprobe.moc
"$tools/rcc" engineprobe.qrc -o qrc.cpp
read -ra flags <<< "$(pkg-config --cflags --libs "${modules[@]}")"
g++ -std=c++20 -Wall -Wextra -I. engineprobe.cpp qrc.cpp "${flags[@]}" -o engineprobe.exe
timeout 300 ./engineprobe.exe input schemes pdf
# Qt turns GL off on software adapters, so ask for SwiftShader.
QT_PROBE_NO_GPU=1 QTWEBENGINE_CHROMIUM_FLAGS="--use-gl=angle --use-angle=swiftshader --enable-unsafe-swiftshader" \
    timeout 120 ./engineprobe.exe webgl
