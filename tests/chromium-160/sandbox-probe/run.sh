#!/usr/bin/env bash
# Use a separate GN root so a sandbox failure can be reproduced before linking Chrome.
set -eo pipefail
test "${MSYSTEM:-}" = UCRT64
here=$(dirname "$(realpath "$0")")
tree=$(realpath "${1:?Pass the prepared Chromium 160 source tree}")
out=$(realpath -m "${2:?Pass a separate output directory}")
test -s "$tree/sandbox/win/src/sandbox_nt_util.cc"
test -s "$tree/v8/system_v8/verify_sdk.py"
mkdir -p "$tree/sandbox_probe" "$out"
cp "$here"/{BUILD.gn,sandbox-probe.cc} "$tree/sandbox_probe/"
source "$MINGW_PREFIX/share/chromium-base-c160/integration/prepare.sh"
prefix=$(cygpath -am "$MINGW_PREFIX")
export RUSTC_BOOTSTRAP=1 NODEJS_EXECUTABLE="$prefix/bin/node.exe"
chromium_args chromium "$prefix" "" > "$out/args.gn"
MSYS2_ARG_CONV_EXCL='*' gn gen "$(cygpath -am "$out")" \
    --root="$(cygpath -am "$tree")" --root-target=//sandbox_probe \
    --script-executable="$prefix/bin/python.exe" --threads=2
read -ra flags <<< "${NINJAFLAGS:--j2}"
ninja -C "$out" "${flags[@]}" sandbox_probe
stage=$(mktemp -d)
trap 'rm -rf -- "$stage"' EXIT
install -Dm755 "$out/sandbox_probe.exe" "$stage/lib/sandbox-probe/sandbox_probe.exe"
"$MINGW_PREFIX/share/chromium-base-c160/bin/sandbox-access.exe" \
    "$stage" sandbox-probe --stage-from "$MINGW_PREFIX/bin"
export PATH="$stage/bin:$PATH"
cd "$stage/lib/sandbox-probe"
timeout 60 ./sandbox_probe.exe
timeout 60 ./sandbox_probe.exe --app-container
