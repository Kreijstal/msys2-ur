#!/usr/bin/env bash
# Run only against fresh copies. Never edit the installed prefix in check().
set -eo pipefail
tool=$(realpath "${1:?Pass sandbox-access.exe}")
stage=$(mktemp -d)
trap 'rm -rf -- "$stage"' EXIT
cd "$stage"
mkdir -p 'test prefix/lib/chromium/locales'
root="$stage/test prefix"
app="$root/lib/chromium"
printf 'int main(void) {return 0;}\n' > stub.c
gcc stub.c -o "$app/chrome.exe"
printf 'int dependency(void) {return 1;}\n' > library.c
printf 'extern int dependency(void); int run(void) {return dependency();}\n' > import.c
mkdir source
gcc -shared library.c -o source/required.dll -Wl,--out-implib,librequired.dll.a
gcc -shared import.c -o "$app/chrome.dll" -L. -lrequired
cp source/required.dll source/unrelated.dll
printf 'locale\n' > "$app/locales/en-US.pak"
printf 'ignore\n' > "$app/private.txt"
printf 'ignore\n' > "$stage/unrelated"
access() {
  MSYS2_ARG_CONV_EXCL='*' icacls.exe "$(cygpath -aw "$1")" | tr -d '\r'
}
access "$app/private.txt" > original
access "$stage/unrelated" > outside
# Refuse hard links before applying changes to any selected file.
ln "$stage/unrelated" "$app/locales/hardlink.pak"
if "$tool" "$root" chromium > rejected 2>&1; then
  echo 'Accepted a linked resource' >&2
  exit 1
fi
grep -q 'regular file' rejected
access "$stage/unrelated" | cmp outside -
rm "$app/locales/hardlink.pak"
"$tool" "$root" chromium --stage-from "$stage/source"
cmp source/required.dll "$root/bin/required.dll"
test ! -e "$root/bin/unrelated.dll"
access "$app/private.txt" | cmp original -
access "$app/chrome.exe" > code
access "$app/locales/en-US.pak" > data
for sid in S-1-15-3-1024-3424233489- S-1-15-3-1024-2302894289-; do
  grep -F "$sid" code | grep -F ':(RX)'
  grep -F "$sid" data | grep -F ':(R)'
done
installed="$root/share/chromium-base-c160/bin/sandbox-access.exe"
install -Dm755 "$tool" "$installed"
"$installed" chromium | grep -F 'Checked 4 runtime files, updated 0'
mkdir "$root/lib/electron"
cp "$app/chrome.exe" "$root/lib/electron/electron.exe"
"$installed" electron | grep -F 'Checked 1 runtime files, updated 1'
cp "$app/chrome.exe" "$root/bin/QtWebEngineProcess.exe"
cp "$app/chrome.dll" "$root/bin/Qt6WebEngineCore.dll"
"$installed" qt6-webengine | grep -F 'Checked 3 runtime files, updated 2'
if "$tool" "$root" other > rejected 2>&1; then
  echo 'Accepted an unknown product' >&2
  exit 1
fi
echo 'PASS sandbox runtime file selection, hard links and repeat installation'
