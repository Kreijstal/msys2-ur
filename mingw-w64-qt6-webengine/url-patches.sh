# Keep the original authorship and source for Qt's custom scheme support.
# Only apply the URL library changes. Blink and content need separate ports.
qt_url_patch() {
    local tmp=$1 commit=$2 hash=$3
    if [[ ! -s "$tmp/$commit.patch" ]]; then
        curl -fsSL "https://github.com/qt/qtwebengine-chromium/commit/$commit.patch" -o "$tmp/$commit.patch"
    fi
    printf '%s  %s\n' "$hash" "$tmp/$commit.patch" | sha256sum -c -
    git apply -p2 --include='url/*' "$tmp/$commit.patch"
}
qt_url_patches() {
    qt_url_patch "$1" c1ad8f3157adeda60af6d89ec3a61e080e943fc1 \
        755a02bb32306c2e54a70e03cbd0d5787949e40eacd29b9f219dc82d3a32562a
    qt_url_patch "$1" aa0123710d6460d43dbd4f6ce317a60e1143edf6 \
        821ced19a7c4eae1948bc9ff96908bd4f77fdad404bbb4ae3690e11d11e48cab
    git apply "$(dirname "$(realpath "${BASH_SOURCE[0]}")")/0002-chromium-url.patch"
}
