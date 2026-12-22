#!/usr/bin/env bash
# Use the new headers and import libraries even if an older engine is installed.
set -eo pipefail
here=$(dirname "$(realpath "$0")")
mode=${1:?Pass --compile, --link, --run or --control}
build=$(realpath "${2:?Pass the CMake build directory or a scratch directory for --control}")
out="$build/profile-check"
mkdir -p "$out"
cd "$out"
modules=(Qt6Test Qt6Widgets Qt6WebChannel Qt6Quick Qt6PrintSupport Qt6Positioning)
flags=(-std=c++20 -Wall -Wextra -Werror -I.)
libs=()
case "$mode" in
    --compile|--link|--run)
        for module in QtWebEngineWidgets QtWebEngineCore; do
            test -s "$build/include/$module/${module}Depends"
            flags+=("-I$build/include/$module")
            libs+=("$build/lib/libQt6${module#Qt}.dll.a")
        done
        test -s "$build/include/QtWebEngineWidgets/QWebEngineView"
        test -s "$build/include/QtWebEngineCore/QWebEngineFrame"
        flags+=("-I$build/include" -DQT_WEBENGINECORE_LIB -DQT_WEBENGINEWIDGETS_LIB)
        unset QT_PROBE_CONTROL
        ;;
    --control)
        modules+=(Qt6WebEngineWidgets)
        if [[ ${MSYSTEM:-} != UCRT64 ]]; then flags+=(-fPIC); fi
        export QT_PROBE_CONTROL=1
        ;;
    *) exit 2 ;;
esac
if [[ $mode == --compile || $mode == --control ]]; then
    "$(pkg-config --variable=libexecdir Qt6Core)/moc" "$here/profile.cpp" -o profile.moc
    g++ "${flags[@]}" $(pkg-config --cflags "${modules[@]}") -c "$here/profile.cpp" -o profile.o
    if [[ $mode == --compile ]]; then exit 0; fi
fi
if [[ $mode == --link || $mode == --control ]]; then
    g++ profile.o "${libs[@]}" $(pkg-config --libs "${modules[@]}") -o profile.exe
    if [[ $mode == --link ]]; then exit 0; fi
fi
if [[ $mode == --run ]]; then
    test -s "$here/../../v8-chromium/check_modules.py"
    export QT_PROBE_DLL_CHECK="$(cygpath -am "$here/../../v8-chromium/check_modules.py")"
    export QT_PROBE_SYSTEM_BIN="$(cygpath -am "$MINGW_PREFIX/bin")"
    unset QTWEBENGINE_DISABLE_SANDBOX
    resources="$build/src/core/Release/AMD64"
    helper="$build/share/qt6/bin/QtWebEngineProcess.exe"
    test -s "$helper"
    test -s "$resources/qtwebengine_resources.pak"
    test -s "$resources/qtwebengine_locales/en-US.pak"
    export PATH="$build/bin:$PATH"
    export QTWEBENGINEPROCESS_PATH="$(cygpath -am "$helper")"
    export QTWEBENGINE_RESOURCES_PATH="$(cygpath -am "$resources")"
    export QTWEBENGINE_LOCALES_PATH="$(cygpath -am "$resources/qtwebengine_locales")"
fi
export QTWEBENGINE_CHROMIUM_FLAGS=--disable-gpu
timeout 240 ./profile.exe
