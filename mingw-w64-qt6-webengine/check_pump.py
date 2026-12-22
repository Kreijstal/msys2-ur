"""Run Qt's Chromium message pump against the installed UCRT64 base SDK."""

import argparse
import os
import shlex
import shutil
import subprocess
import tempfile
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("qt", type=Path, help="Patched Qt WebEngine directory")
    parser.add_argument("out", type=Path, help="QtWebEngineCore GN output directory")
    args = parser.parse_args()
    core = args.qt.resolve() / "src/core"
    out = args.out.resolve()
    here = Path(__file__).resolve().parent
    rules = (out / "obj/qtcore/QtWebEngineCore.ninja").read_text().splitlines()
    flags = []
    for key, line in zip(("defines", "include_dirs", "cflags", "cflags_cc"), rules):
        if not line.startswith(key + " = "):
            raise ValueError(f"Missing GN flags for {key}")
        flags.extend(shlex.split(line.split(" = ", 1)[1].replace("$:", ":")))
    source = (core / "browser_main_parts_qt.cpp").read_text()
    start = source.index("class MessagePumpForUIQt : public base::MessagePump")
    end = source.index("\n};", start) + 3
    prefix = Path(shutil.which("g++")).resolve().parents[1]
    with tempfile.TemporaryDirectory() as directory:
        tmp = Path(directory)
        (tmp / "pump.inc").write_text(source[start:end])
        moc = prefix / "share/qt6/bin/moc.exe"
        scheduler = core / "api/qwebenginemessagepumpscheduler.cpp"
        subprocess.run(
            [
                moc,
                "-DQT_BUILD_WEBENGINECORE_LIB",
                *[f for f in flags if f.startswith("-I")],
                scheduler.with_name("qwebenginemessagepumpscheduler_p.h"),
                "-o",
                tmp / "moc_qwebenginemessagepumpscheduler_p.cpp",
            ],
            cwd=out,
            check=True,
        )
        exe = tmp / "qt_pump_probe.exe"
        subprocess.run(
            [
                "g++",
                "-I" + str(tmp),
                *flags,
                "-O0",
                "-g0",
                here / "pump.cc",
                scheduler,
                "-o",
                exe,
                "-lQt6Core",
                *sorted((prefix / "lib/chromium-c160").glob("*.dll.a")),
                *sorted((prefix / "lib/v8-c160").glob("*.dll.a")),
            ],
            cwd=out,
            check=True,
        )
        subprocess.run(
            [exe],
            cwd=tmp,
            timeout=30,
            check=True,
            env={**os.environ, "QT_PROBE_DLL_DIR": str(prefix / "bin")},
        )


if __name__ == "__main__":
    main()
