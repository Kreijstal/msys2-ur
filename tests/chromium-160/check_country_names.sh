#!/usr/bin/env bash
# Link and compare the Autofill generators against the installed ICU and base SDK.
set -eo pipefail
test "${MSYSTEM:-}" = UCRT64
test "$#" = 3 || { echo "Usage: $0 CHROMIUM_OUT ELECTRON_OUT QT_OUT" >&2; exit 2; }

here=$(dirname "$(realpath "$0")")
stage=$(mktemp -d)
trap 'rm -rf -- "$stage"' EXIT
for product in chromium electron qt; do
    out=$1
    shift
    python -B "$here/check_objects.py" "$product" "$out" country_data generate_country_native_names
    g++ "$out"/private-check/{country_data,generate_country_native_names}.o \
        -o "$stage/$product.exe" -L"$MINGW_PREFIX/lib/chromium-c160" \
        -lbase-c160 -lbase_i18n-c160 \
        -lbase_allocator_partition_allocator_src_partition_alloc_allocator_core-c160 \
        -licudt -licuin -licuuc
    objdump -p "$stage/$product.exe" > "$stage/imports"
    for lib in base-c160 base_i18n-c160 'libicuuc[0-9]+'; do
        grep -Eiq "DLL Name: ${lib}[.]dll" "$stage/imports"
    done
    (
        cd "$stage"
        timeout 90 "./$product.exe" --output-file-path="$product.h"
        grep -Fq '{u"ÖSTERREICH", "AT"}' "$product.h"
        grep -Fq '{u"日本", "JP"}' "$product.h"
        cmp chromium.h "$product.h"
    )
done
echo "PASS Autofill country names match in all three builds"
