#!/usr/bin/env bash
# Exercise the package function with a real CMake installation and small files.
set -eo pipefail
recipe=$(realpath "$(dirname "$0")/PKGBUILD")
scratch=$(mktemp -d)
trap 'rm -rf -- "$scratch"' EXIT
cd "$scratch"
export MINGW_PREFIX=/ucrt64 MINGW_PACKAGE_PREFIX=mingw-w64-ucrt-x86_64
source "$recipe"
_integration=$(realpath "$(dirname "$recipe")/../../../mingw-w64-chromium-base-c160")
pkgdir="$PWD/packaged files"
mkdir -p "$_qt/LICENSES"
printf 'license\n' > "$_qt/LICENSES/LICENSE.txt"
printf 'license\n' > "$_qt/LICENSE.Chromium"
printf 'core\n' > Qt6WebEngineCore.dll
printf 'helper\n' > QtWebEngineProcess.exe
printf 'converter\n' > qwebengine_convert_dict.exe
cat > CMakeLists.txt <<'EOF'
cmake_minimum_required(VERSION 3.20)
project(staging NONE)
install(FILES Qt6WebEngineCore.dll DESTINATION bin)
install(FILES QtWebEngineProcess.exe qwebengine_convert_dict.exe DESTINATION share/qt6/bin)
install(FILES Qt6WebEngineCore.debug DESTINATION bin OPTIONAL)
EOF
# The Windows configure step records the drive and MSYS2 root in the prefix.
prefix=/msys64/ucrt64
if command -v cygpath >/dev/null; then
    prefix=$(cygpath -am "$MINGW_PREFIX")
fi
cmake -S . -B qt-build -G Ninja -DCMAKE_INSTALL_PREFIX="$prefix"
package
dest="$pkgdir$MINGW_PREFIX"
cmp Qt6WebEngineCore.dll "$dest/bin/Qt6WebEngineCore.dll"
cmp QtWebEngineProcess.exe "$dest/bin/QtWebEngineProcess.exe"
cmp qwebengine_convert_dict.exe "$dest/share/qt6/bin/qwebengine_convert_dict.exe"
test ! -e "$dest/share/qt6/bin/QtWebEngineProcess.exe"
test -s "$dest/share/licenses/qt6-webengine/LICENSE.Chromium"
hook="$pkgdir/usr/share/libalpm/hooks/$MINGW_PACKAGE_PREFIX-qt6-webengine-sandbox-c160.hook"
grep -Fxq 'Target = ucrt64/bin/QtWebEngineProcess.exe' "$hook"
test "$(find "$pkgdir" -mindepth 1 -maxdepth 1 ! -name usr -print)" = "$dest"
# Reproduce an install from a Qt build with separate debug info enabled.
printf 'symbols\n' > Qt6WebEngineCore.debug
if package > debug-install.log 2>&1; then
    echo "Package accepted an installed debug file" >&2
    exit 1
fi
grep -Fq 'Unexpected bundled dependencies or debug files' debug-install.log
echo 'PASS Qt WebEngine staging, helper and dictionary paths, and debug file rejection'
