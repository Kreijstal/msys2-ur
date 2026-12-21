#!/usr/bin/env bash
# Prepare an isolated Qt core graph with the installed Chromium 160 SDK.
# Pass the same makepkg source cache and Microsoft Git checkouts as Chromium.
set -eo pipefail
test "${MSYSTEM:-}" = UCRT64
here=$(dirname "$(realpath "$0")")
repo=$(realpath "$here/../../..")
qt=$(realpath "${1:?Pass a disposable Qt WebEngine checkout}")
additions=$(realpath "${2:?Pass Qt Chromium additions}")
srcdir=$(realpath "${3:?Pass the Chromium recipe source directory}")
work=$(realpath -m "${4:?Pass a new directory for the Qt build}")
source "$repo/tests/chromium-160/chromium/PKGBUILD"
source "$_integration/prepare.sh"
archive="$srcdir/$_archive"
printf '%s  %s\n' "${sha256sums[0]}" "$archive" | sha256sum -c -
test "$(git -C "$srcdir"/multimedia-redirection rev-parse HEAD)" = "$_mmr_commit"
test "$(git -C "$srcdir"/webauthn rev-parse HEAD)" = "$_webauthn_commit"
mkdir "$work"
tree="$work/$_src"
chromium_extract "$archive" "$tree"
chromium_patch "$tree"
bash "$here/core-graph.sh" "$qt" "$additions" "$tree"
chromium_unbundle "$tree" "$_integration/crubit" \
    "$(cygpath -m "${MINGW_PREFIX}/share/v8-c160/integration")"
install -Dm755 "${MINGW_PREFIX}/bin/node.exe" "$tree/third_party/node/win/node.exe"
chromium_browser_tools "$tree"
chromium_configure "$tree" "$work/out" qtwebengine QtWebEngineCore
python -B "$here/check_generated.py" "$work/out"
