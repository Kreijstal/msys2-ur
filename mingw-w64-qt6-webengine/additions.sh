#!/usr/bin/env bash
# Export Qt-specific files only. Do not copy Qt's Chromium 152 sources.
set -eo pipefail
repo=$(realpath "${1:?Pass a Git checkout of qt/qtwebengine-chromium}")
out=${2:?Pass a new destination directory}
commit=754ecd3c2f40827877b32c56d1dab2432059397b
git -C "$repo" cat-file -e "$commit^{commit}"
mkdir "$out"
mkdir "$out/qtwebengine"
git -C "$repo" archive "$commit:chromium/qtwebengine" \
    ':(exclude)common/media/webrtc_logging.mojom' | tar -xf - -C "$out/qtwebengine"
git -C "$repo" show "$commit:chromium/extensions/common/api/_webengine_api_features.json" \
    > "$out/_webengine_api_features.json"
mkdir -p "$out/chrome/browser/profiles"
for path in chrome/browser/profiles/profile.{cc,h}; do
    git -C "$repo" show "$commit:chromium/$path" > "$out/$path"
done
