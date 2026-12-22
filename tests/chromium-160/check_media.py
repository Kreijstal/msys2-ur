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


def build(out, target, stage, installed):
    rule = (out / "obj" / check_graph.LINKS[target]).read_text()
    check_graph.check_link(rule, installed)
    libraries = check_graph.link_libraries(rule)
    # Use this product's MinGW wrapper for GN's MSVC-style -lfoo.lib flags.
    with (out / "toolchain.ninja").open() as stream:
        command = next(line for line in stream if '/gcc_link_wrapper.py"' in line)
    wrapper = re.search(r'"([^"]+/gcc_link_wrapper\.py)"', command)[1]
    exe = stage / f"{target}.exe"
    subprocess.run(
        [
            sys.executable,
            "-B",
            wrapper,
            "--output",
            exe,
            "--",
            "g++",
            "-x",
            "c",
            HERE / "media-imports.c",
            "-x",
            "none",
            "-o",
            exe,
            "-Wl,--start-group",
            *libraries,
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
