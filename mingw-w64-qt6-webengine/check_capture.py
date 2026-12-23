"""Test the Qt window capture object built by check_objects.py --qt-capture."""

import argparse
import shlex
import shutil
import subprocess
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path, help="QtWebEngineCore GN output directory")
    parser.add_argument("--compile-only", action="store_true", help="Run the exe separately on a Windows desktop")
    args = parser.parse_args()
    out = args.out.resolve()
    rules = (out / "obj/qtcore/qtwebengine_sources.ninja").read_text().splitlines()
    flags = []
    for key, line in zip(("defines", "include_dirs", "cflags", "cflags_cc"), rules):
        if not line.startswith(key + " = "):
            raise ValueError(f"Missing GN flags for {key}")
        flags.extend(shlex.split(line.split(" = ", 1)[1].replace("$:", ":")))
    prefix = Path(shutil.which("g++")).resolve().parents[1]
    obj = out / "private-check/window_capture_win.o"
    if not obj.is_file():
        parser.error("Build the Qt capture objects with check_objects.py qt OUT --qt-capture first")
    exe = obj.with_name("check_capture.exe")
    subprocess.run(
        [
            "g++", *flags, "-O0", "-g0",
            Path(__file__).resolve().with_name("capture.cc"),
            obj, "-o", exe,
            prefix / "lib/chromium-c160/libbase-c160.dll.a", "-luser32",
        ],
        cwd=out,
        check=True,
    )
    if not args.compile_only:
        subprocess.run([exe], cwd=out, check=True)


if __name__ == "__main__":
    main()
