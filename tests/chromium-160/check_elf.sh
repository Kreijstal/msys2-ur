#!/usr/bin/env bash
# Check early startup with a minimal host and optionally the real launcher.
set -euo pipefail
test "${MSYSTEM:-}" = UCRT64
src=$(realpath "${1:?Pass the prepared Chromium source directory}")
out=$(realpath "${2:?Pass the Chromium GN output directory}")
if [[ $# == 3 ]]; then
    launcher=$(realpath "$3")
    test -s "$launcher"
elif [[ $# != 2 ]]; then
    exit 2
fi
here=$(dirname "$(realpath "$0")")
stage=$(mktemp -d)
trap 'rm -rf -- "$stage"' EXIT
export PATH="$MINGW_PREFIX/bin:/usr/bin:$PATH"
mkdir "$stage/profile"
cp "$out/chrome_elf.dll" "$stage/"
cd "$stage"
C160_BIN=$(cygpath -am "$MINGW_PREFIX/bin")
export C160_BIN
build_probe() {
    g++ -std=c++23 -I"$src" "$@" "$here/elf-probe.cc" "$out/libchrome_elf.dll.a"
}
build_probe -o chrome.exe
timeout 30 ./chrome.exe --user-data-dir="$(cygpath -aw profile)"
if [[ $# == 2 ]]; then
    exit 0
fi

# Only the temporary directory gets test DLLs. Distinct exit codes identify
# the exported function and the process type recognized by chrome_elf.
cp "$launcher" chrome.exe
build_probe -shared -DPROBE_ENTRY=ChromeMain -DPROBE_CODE=40 -o browser-probe.dll
build_probe -shared -DPROBE_ENTRY=ChromeRendererMain -DPROBE_CODE=50 -o renderer-probe.dll
python -B - <<'PY'
from pathlib import Path
import subprocess

root = Path.cwd()
command = [root / "chrome.exe", f"--user-data-dir={root / 'profile'}"]
renderer = ["--type=renderer", "/prefetch:1"]
separate = [*renderer, "--separate-renderer-binary"]

def check(name, expected, args=()):
    code = subprocess.run([*command, *args], timeout=30).returncode
    if code != expected:
        raise SystemExit(f"{name} returned {code:#x}, expected {expected}")
    print(f"PASS {name} ({code})", flush=True)

missing = 7  # CHROME_RESULT_CODE_MISSING_DATA
check("missing browser DLL", missing)
Path("browser-probe.dll").rename("chrome.dll")
check("browser ChromeMain", 40)
check("renderer ChromeMain", 41, renderer)
check("missing separate renderer DLL", missing, separate)
Path("renderer-probe.dll").rename("chrome_renderer.dll")
check("renderer ChromeRendererMain", 51, separate)
check("renderer ChromeMain with both DLLs present", 41, renderer)
PY
