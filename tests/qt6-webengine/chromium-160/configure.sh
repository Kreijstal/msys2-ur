#!/usr/bin/env bash
# Reconfigure a prepared Qt checkout against the currently installed SDK.
set -eo pipefail
test "${MSYSTEM:-}" = UCRT64
here=$(dirname "$(realpath "$0")")
qt=$(realpath "${1:?Pass the patched Qt WebEngine directory}")
work=$(realpath "${2:?Pass the build working directory}")
tree=$(realpath "$qt/src/3rdparty/chromium")
test -f "$tree/qtcore/BUILD.gn"
prefix=$(cygpath -am "$MINGW_PREFIX")
integration="$MINGW_PREFIX/share/chromium-base-c160/integration"
source "$integration/prepare.sh"
export NINJAFLAGS="${NINJAFLAGS:--j2}"
export RUSTC_BOOTSTRAP=1 NODEJS_EXECUTABLE="$prefix/bin/node.exe"
chromium_args qtwebengine "$prefix" "" > "$work/profile.gn"
engine="$prefix/share/chromium-engine-c160"
cat >> "$work/profile.gn" <<'EOF'
# Runs on the shared engine DLL, which was built with the same settings.
enable_vulkan=true
blink_heap_inside_shared_library=true
shared_engine=true
enable_pdf_save_to_drive=false
disable_fieldtrial_testing_config=true
# QtWebEngineProcess.exe is not the application, so the sandbox finds its parts by name.
heterogeneous_executables=true
# Compile the groups in the engine's units.json together.
use_jumbo_units=true
EOF
build="$work/qt-build"
out="$build/src/core/Release/AMD64"
# Qt PDF is a separate MSYS2 package. Enable WebEngine's own PDF support.
# The stock Chromium driver target produces chromedriver. Qt expects webenginedriver.
cmake -S "$qt" -B "$build" -GNinja \
    -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX="$prefix" \
    -DPython3_EXECUTABLE="$prefix/bin/python.exe" \
    -DQT_SHOW_EXTRA_IDE_SOURCES=OFF -DQT_BUILD_EXAMPLES=OFF -DQT_BUILD_TESTS=OFF \
    -DQT_GENERATE_SBOM=OFF -DFEATURE_webengine_v8_context_snapshot=OFF \
    -DFEATURE_qtpdf_build=OFF -DFEATURE_webengine_printing_and_pdf=ON \
    -DFEATURE_webenginedriver=OFF \
    -DFEATURE_webengine_vulkan=ON \
    -DFEATURE_webengine_system_icu=ON -DFEATURE_webengine_native_spellchecker=ON \
    -DQTWEBENGINE_SHARED_INTEGRATION="$(cygpath -am "$here")" \
    -DQTWEBENGINE_SHARED_CHROMIUM="$(cygpath -am "$tree")" \
    -DQTWEBENGINE_SHARED_ARGS="$(cygpath -am "$work/profile.gn")" \
    -DQTWEBENGINE_SHARED_ENGINE="$engine" \
    -DQTWEBENGINE_SHARED_ENGINE_LIB="$prefix/lib/chromium-c160/libengine-c160.dll.a"
cmake --build "$build" --target WebEngineCore_sync_headers WebEngineWidgets_sync_headers runGn_core_Release_AMD64
MSYS2_ARG_CONV_EXCL='*' python -B "$prefix/share/chromium-base-c160/integration/shims.py" \
    --source "$(cygpath -am "$tree")" --out "$(cygpath -am "$out")"
bash "$here/check_profile.sh" --compile "$build"
MSYS2_ARG_CONV_EXCL='*' python -B "$prefix/share/chromium-base-c160/integration/gate.py" \
    --manifest "$prefix/share/chromium-base-c160/manifest.json" \
    --source "$(cygpath -am "$tree")" --out "$(cygpath -am "$out")" \
    --allow base/generated_build_date.h --allow base/version_info/version_info_values.h
python -B "$here/check_generated.py" "$out"
python -B "$here/check_api.py" "$build"
