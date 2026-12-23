"""Resolve the application library lists and verify deployed UCRT64 media DLLs."""

import argparse
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from threading import Timer

import check_graph

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "v8-chromium"))
import check_modules


def qt_response(out, stage, libraries):
    # CMake passes the exported arguments straight to g++. Running them
    # through gcc_link_wrapper.py would hide invalid -lfoo.lib flags.
    response = out / "QtWebEngineCore_libs.rsp"
    lines = response.read_text(encoding="utf-8").splitlines()
    copied = out.parents[3] / "CMakeFiles_QtWebEngineCore_Release_libs.rsp"
    if copied.exists() and copied.read_text(encoding="utf-8").splitlines() != lines:
        raise ValueError(f"Stale Qt link response {copied}")
    expected = [
        lib.removesuffix(".lib") if lib.startswith("-l") else (out / lib).as_posix()
        for lib in libraries
    ]
    # The export appends GN's local Rust crates after the external libs.
    # Those crates are built later. Keep the original quoting and ordering.
    selected = lines[: len(libraries)]
    if selected != [f'"{lib}"' for lib in expected]:
        raise ValueError(f"Qt link response disagrees with GN libraries in {response}")
    probe = stage / response.name
    probe.write_text("\n".join(selected) + "\n", encoding="utf-8")
    return "@" + str(probe)


def build(out, target, stage, installed):
    rule = (out / "obj" / check_graph.LINKS[target]).read_text()
    check_graph.check_link(rule, installed)
    libraries = check_graph.link_libraries(rule)
    exe = stage / f"{target}.exe"
    driver = []
    if target == "QtWebEngineCore":
        args = [qt_response(out, stage, libraries)]
    else:
        with (out / "toolchain.ninja").open() as stream:
            command = next(line for line in stream if '/gcc_link_wrapper.py"' in line)
        wrapper = re.search(r'"([^"]+/gcc_link_wrapper\.py)"', command)[1]
        driver = [sys.executable, "-B", wrapper, "--output", exe, "--"]
        args = libraries
    subprocess.run(
        [
            *driver,
            "g++",
            "-x",
            "c",
            HERE / "media-imports.c",
            "-x",
            "none",
            "-o",
            exe,
            "-Wl,--start-group",
            *args,
            "-Wl,--end-group",
        ],
        cwd=out,
        check=True,
        timeout=120,
    )
    return exe, len(libraries)


def audit(exe, system_bin):
    env = os.environ.copy()
    env["PATH"] = str(system_bin) + os.pathsep + env["PATH"]
    with subprocess.Popen(
        [exe],
        cwd=exe.parent,
        env=env,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
    ) as process:
        timeout = Timer(30, process.kill)
        timeout.start()
        try:
            if process.stdout.readline().strip() != b"ready":
                raise RuntimeError(
                    f"{exe.name} could not initialize its media libraries"
                )
            check_modules.verify_media(
                exe.stem, check_modules.loaded_modules(process.pid), system_bin
            )
            process.stdin.write(b"q")
            process.stdin.flush()
            if process.wait(timeout=10):
                raise RuntimeError(f"{exe.name} failed at exit")
        finally:
            timeout.cancel()
            if process.poll() is None:
                process.kill()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prefix", type=Path, required=True)
    for product in check_graph.TARGETS:
        parser.add_argument("--" + product, type=Path, required=True)
    args = parser.parse_args()
    if os.environ.get("MSYSTEM") != "UCRT64":
        parser.error("run from UCRT64")
    prefix = args.prefix.resolve()
    installed = check_graph.installed_libraries(prefix)
    with tempfile.TemporaryDirectory() as tmp:
        for product, target in check_graph.TARGETS.items():
            out = getattr(args, product).resolve()
            targets = (target, "chrome_renderer") if target == "chrome" else (target,)
            for name in targets:
                exe, count = build(out, name, Path(tmp).resolve(), installed)
                audit(exe, prefix / "bin")
                print(
                    f"PASS {name} resolved {count} link inputs and loaded seven shared media DLLs"
                )


if __name__ == "__main__":
    main()
