#!/usr/bin/env bash
# Link the three independently compiled Blink generators against the installed SDK.
set -eo pipefail
test "${MSYSTEM:-}" = UCRT64
test "$#" = 3 || { echo "Usage: $0 CHROMIUM_OUT ELECTRON_OUT QT_OUT" >&2; exit 2; }

stage=$(mktemp -d)
trap 'rm -rf -- "$stage"' EXIT
for product in chromium electron qt; do
    object=$1/private-check/character_property_data_generator.o
    shift
    test -s "$object"
    g++ "$object" -o "$stage/$product.exe" -L"$MINGW_PREFIX/lib/chromium-c160" \
        -lbase-c160 -licuin -licuuc -licudt
    objdump -p "$stage/$product.exe" > "$stage/imports"
    for lib in base-c160 'libicuin[0-9]+' 'libicuuc[0-9]+'; do
        grep -Eiq "DLL Name: ${lib}[.]dll" "$stage/imports"
    done
done

cd "$stage"
for mode in absent empty; do
    # The unbundled ICU target can leave a zero-byte data file.
    if [[ $mode == empty ]]; then touch icudtl.dat; fi
    for product in chromium electron qt; do
        name=$mode-$product
        timeout 90 "./$product.exe" "$name.cc" "$name.h"
        grep -Fq 'namespace blink' "$name.cc"
        grep -Fq 'kFastLineBreakTable' "$name.h"
        cmp absent-chromium.cc "$name.cc"
        cmp absent-chromium.h "$name.h"
    done
done
echo "PASS Blink character and line break tables match in all three builds"
