#!/usr/bin/env bash
# Apply only to a disposable, freshly prepared Chromium 160 tree.
# The resulting GN graph exercises the Qt frontend and the Chromium libraries.
set -eo pipefail
here=$(dirname "$(realpath "$0")")
qt=$(realpath "${1:?Pass a disposable Qt WebEngine checkout}")
additions=$(realpath "${2:?Pass Qt Chromium source additions}")
cd "${3:?Pass the patched Chromium source tree}"
test "$(paste -sd. chrome/VERSION | sed -E 's/[A-Z]+=//g')" = 160.0.8195.45
test ! -e qtcore && test ! -e qtwebengine && test ! -e url/url_util_qt.h || {
    echo 'Start after chromium_patch and before the product patches.' >&2
    exit 1
}
test -f v8/system_v8/verify_sdk.py
test -f v8/include/v8.h
# The sparse checkout contains only Qt's additions from its Chromium 152 branch.
(
    cd "$additions"
    printf '%s  %s\n' 4f3d1ccd83b85fd97f81529ee8ffeded26ed179ee23bbec82e54df5a78c4af9c \
        _webengine_api_features.json | sha256sum -c -
    printf '%s  %s\n' b9316ccc86e6ee575e49be32f4b9cfc240cb83dc4d03ff8ea0b1fc52117f25b6 \
        chrome/browser/profiles/profile.h \
        a92c9e0e930266af9c1cdbab266f673cfbe0c3c1f5b44d67aedc8dda2991975e \
        chrome/browser/profiles/profile.cc | sha256sum -c -
    cd qtwebengine
    hash=$(find . -type f -print0 | LC_ALL=C sort -z | xargs -0 sha256sum --binary | sha256sum)
    test "${hash%% *}" = 5e0962747c16fedbb125c79ad420018cf9dc058615ed79b2062da059dff1a8ba
)
source "$here/url-patches.sh"
qt_url_patches "$additions"
cp -r "$additions/qtwebengine" .
# The Qt profile class delegates preferences and private browsing to Qt.
cp "$additions"/chrome/browser/profiles/profile.{cc,h} chrome/browser/profiles/
cp "$additions/_webengine_api_features.json" extensions/common/api/
patch --binary --batch -s -F0 -Np1 -i "$here/0003-chromium-qtcore.patch"
patch --binary --batch -s -F0 -Np1 -i "$here/0005-cookie-filter.patch"
patch --binary --batch -s -F0 -Np1 -d "$qt" -i "$here/0001-adapt-core-apis.patch"
echo 'exec_script_allowlist += [ "//qtcore/BUILD.gn" ]' >> .gn
mkdir qtcore
if [[ ${MSYSTEM:-} == UCRT64 ]]; then
    qt=$(cygpath -m "$qt")
fi
cmake -DWEBENGINE_ROOT_SOURCE_DIR="$qt" \
    -DMOC="$(pkg-config --variable=libexecdir Qt6Core)/moc" \
    -DOUT="$PWD/qtcore/BUILD.gn" -P "$here/core-graph.cmake"
