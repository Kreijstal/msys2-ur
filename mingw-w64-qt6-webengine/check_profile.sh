#!/usr/bin/env bash
# Use the new headers and import libraries even if an older engine is installed.
set -eo pipefail
here=$(dirname "$(realpath "$0")")
mode=${1:?Pass --compile, --link, --run, --installed or --control}
build=$(realpath "${2:?Pass the CMake build directory or a scratch directory for --control}")
out="$build/profile-check"
mkdir -p "$out"
cd "$out"
modules=(Qt6Test Qt6Widgets Qt6WebChannel Qt6Quick Qt6PrintSupport Qt6Positioning)
flags=(-std=c++20 -Wall -Wextra -Werror -I.)
libs=()
case "$mode" in
    --compile|--link)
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
    --run|--installed)
        test "${MSYSTEM:-}" = UCRT64
        test -s "$out/profile.exe"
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
    pkg_flags=$(pkg-config --cflags "${modules[@]}")
    read -ra includes <<< "$pkg_flags"
    g++ "${flags[@]}" "${includes[@]}" -c "$here/profile.cpp" -o profile.o
    if [[ $mode == --compile ]]; then exit 0; fi
fi
if [[ $mode == --link || $mode == --control ]]; then
    pkg_libs=$(pkg-config --libs "${modules[@]}")
    read -ra libraries <<< "$pkg_libs"
    g++ profile.o "${libs[@]}" "${libraries[@]}" -o profile.exe
    if [[ $mode == --link ]]; then exit 0; fi
fi
media="$here/../tests/v8-chromium/browser.html"
test -s "$media"
export QT_PROBE_MEDIA
if [[ ${MSYSTEM:-} == UCRT64 ]]; then
    QT_PROBE_MEDIA=$(cygpath -am "$media")
else
    QT_PROBE_MEDIA=$(realpath "$media")
fi
if [[ $mode == --run || $mode == --installed ]]; then
    test -s "$here/../tests/v8-chromium/check_modules.py"
    export QT_PROBE_DLL_CHECK QT_PROBE_SYSTEM_BIN
    QT_PROBE_DLL_CHECK=$(cygpath -am "$here/../tests/v8-chromium/check_modules.py")
    QT_PROBE_SYSTEM_BIN=$(cygpath -am "$MINGW_PREFIX/bin")
    unset QTWEBENGINE_DISABLE_SANDBOX
    if [[ $mode == --installed ]]; then
        resources="$MINGW_PREFIX/share/qt6/resources"
        locales="$MINGW_PREFIX/share/qt6/translations/qtwebengine_locales"
        helper="$MINGW_PREFIX/bin/QtWebEngineProcess.exe"
        export PATH="$MINGW_PREFIX/bin:$PATH"
    else
        resources="$build/src/core/Release/AMD64"
        locales="$resources/qtwebengine_locales"
        helper="$build/share/qt6/bin/QtWebEngineProcess.exe"
        export PATH="$build/bin:$MINGW_PREFIX/bin:$PATH"
    fi
    test -s "$helper"
    test -s "$resources/qtwebengine_resources.pak"
    test -s "$locales/en-US.pak"
    export QTWEBENGINEPROCESS_PATH QTWEBENGINE_RESOURCES_PATH QTWEBENGINE_LOCALES_PATH
    QTWEBENGINEPROCESS_PATH=$(cygpath -am "$helper")
    QTWEBENGINE_RESOURCES_PATH=$(cygpath -am "$resources")
    QTWEBENGINE_LOCALES_PATH=$(cygpath -am "$locales")
fi
# Most pages in this test have no view. Keep their renderers scheduled
# while a parallel build occupies the Windows worker.
export QTWEBENGINE_CHROMIUM_FLAGS="--disable-gpu --disable-renderer-backgrounding"
timeout 240 ./profile.exe
