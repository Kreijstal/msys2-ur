#!/usr/bin/env bash
# Run in a Linux checkout after the Qt frontend and Qt Chromium patches.
set -euo pipefail
probe=$(dirname "$(realpath "$0")")
core=$(realpath "${1:?Pass patched Qt WebEngine source}/src/core")
cd "${2:?Pass Chromium source with the Qt additions}"
test -f qtwebengine/browser/qtwebchannel.mojom
test "$(paste -sd. chrome/VERSION | sed -E 's/[A-Z]+=//g')" = 160.0.8195.45
node_path=third_party/node/linux/node-linux-x64/bin/node
if [[ ! -x "$node_path" ]]; then
    # Match the Linux build tool pinned in Chromium's DEPS.
    dir=$(mktemp -d)
    trap 'rm -rf "$dir"' EXIT
    curl -fsSL https://storage.googleapis.com/chromium-nodejs/4ed1feeeaab164c5be794cc58f6ba87a50e8718a \
        -o "$dir/node.tar.gz"
    printf '%s  %s\n' 17abfaa0adf2423b4498a546f9ed290adec36915c15fea362219d82f5438415e "$dir/node.tar.gz" | sha256sum -c -
    mkdir -p third_party/node/linux
    tar -xf "$dir/node.tar.gz" -C third_party/node/linux node-linux-x64/bin/node
fi
test "$("$node_path" --version)" = v26.13.1
go_tool=third_party/dawn/tools/golang/linux-amd64/bin/go
if [[ ! -x "$go_tool" ]]; then
    mkdir -p "${go_tool%/*}"
    ln -s "$(command -v go)" "$go_tool"
fi
out=${OUT_DIR:-$PWD/out/qt-renderer}
mkdir -p "$out" qt_renderer_probe/{api,renderer,renderer_host}
cp "$probe"/BUILD.gn qt_renderer_probe/
cp "$core"/api/qtwebenginecoreglobal{,_p}.h qt_renderer_probe/api/
for module in Qt6Core Qt6WebEngineCore; do
    include=$(pkg-config --variable=includedir "$module")
    version=$(pkg-config --modversion "$module")
    part=Qt${module#Qt6}
    mkdir -p "qt_renderer_probe/inc/$part"
    ln -sfn "$include/$part/$version/$part/private" "qt_renderer_probe/inc/$part/private"
done
cp "$core/api/qtwebenginecoreglobal.h" qt_renderer_probe/inc/QtWebEngineCore/
targets=()
for file in renderer/{content_settings_observer_qt,render_configuration,render_frame_observer_qt,web_channel_ipc_transport,web_engine_page_render_frame} renderer_host/web_channel_ipc_transport_host; do
    cp "$core/$file.cpp" "$core/$file.h" "qt_renderer_probe/${file%/*}/"
    targets+=("obj/qt_renderer_probe/qt_renderer_probe/${file##*/}.o")
done
{
    cat "$probe/../url-probe/args.gn"
    echo 'v8_use_metagen = false'
} >"$out/args.gn"
buildtools/linux64/gn gen "$out" --root-target=//qt_renderer_probe --script-executable=/usr/bin/python3
ninja -C "$out" -j"${JOBS:-3}" -k4 "${targets[@]}"
