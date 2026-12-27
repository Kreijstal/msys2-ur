#!/usr/bin/env bash
# Add Qt's own files to a freshly prepared Chromium 160 tree that already has
# the engine's changes, and write the GN file of the Qt frontend.
set -eo pipefail
here=$(dirname "$(realpath "$0")")
qt=$(realpath "${1:?Pass a disposable Qt WebEngine checkout}")
additions=$(realpath "${2:?Pass Qt Chromium source additions}")
cd "${3:?Pass the patched Chromium source tree}"
test "$(paste -sd. chrome/VERSION | sed -E 's/[A-Z]+=//g')" = 160.0.8195.45
test ! -e qtcore && test ! -e qtwebengine
# The Qt profile class delegates preferences and private browsing to Qt.
cp -r "$additions/." .
patch --binary --batch -s -F0 -Np1 -i "$here/0003-chromium-qtcore.patch"
patch --binary --batch -s -F0 -Np1 -d "$qt" -i "$here/0001-adapt-core-apis.patch"
mkdir qtcore
if [[ ${MSYSTEM:-} == UCRT64 ]]; then
    qt=$(cygpath -m "$qt")
fi
cmake -DWEBENGINE_ROOT_SOURCE_DIR="$qt" \
    -DMOC="$(pkg-config --variable=libexecdir Qt6Core)/moc" \
    -DOUT="$PWD/qtcore/BUILD.gn" -P "$here/core-graph.cmake"
