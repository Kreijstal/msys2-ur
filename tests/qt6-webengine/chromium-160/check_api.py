"""Compile Qt's public WebEngineCore implementation without waiting for the DLL link."""

import argparse
import json
import re
import subprocess
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("build", type=Path, help="Qt CMake build directory")
    parser.add_argument(
        "sources", nargs="*", help="Optional source basenames without .cpp"
    )
    args = parser.parse_args()
    build = args.build.resolve()
    out = build / "api-check"
    out.mkdir(exist_ok=True)
    # The upstream target depends on all of Chromium. Use CMake's own automoc
    # and compiler commands in isolation, saving objects outside Ninja's graph.
    info = "src/core/api/CMakeFiles/WebEngineCore_autogen.dir/AutogenInfo.json"
    subprocess.run(
        ["cmake", "-E", "cmake_autogen", info, "Release"], cwd=build, check=True
    )
    rule = "CXX_COMPILER__WebEngineCore_unscanned_Release"
    records = json.loads(
        subprocess.check_output(["ninja", "-t", "compdb", "-x", rule], cwd=build)
    )
    commands = {}
    for entry in records:
        # A compiler invocation with -include also works without the PCH.
        if entry["output"].endswith(".gch"):
            continue
        name = Path(entry["file"]).stem
        if args.sources and name not in args.sources:
            continue
        if (
            not entry["output"]
            .replace("\\", "/")
            .startswith("src/core/api/CMakeFiles/WebEngineCore.dir/")
        ):
            continue
        if name in commands or not re.fullmatch(r"[a-z0-9_]+", name):
            raise ValueError(f"Unexpected API object name {name}")
        command, count = re.subn(
            r" -MD -MT .*? -MF .*? -o .*? -c ", " -c ", entry["command"]
        )
        if count != 1 or "fixture" in command or not command.endswith(".cpp"):
            raise ValueError(f"Unexpected compile rule for {name}")
        commands[name] = command + f" -o api-check/{name}.obj"
    required = args.sources or [
        "qwebengineprofile",
        "qwebenginepage",
        "qwebengineurlscheme",
    ]
    if missing := set(required) - commands.keys():
        raise ValueError(f"Missing API compile commands {sorted(missing)}")
    failed = []
    for index, (name, command) in enumerate(commands.items(), start=1):
        with (out / (name + ".log")).open("w") as log:
            result = subprocess.run(
                command,
                cwd=build,
                check=False,
                stdout=log,
                stderr=subprocess.STDOUT,
            )
        if result.returncode:
            failed.append(name)
        print(f"[{index}/{len(commands)}] {name} {result.returncode}", flush=True)
    if failed:
        raise SystemExit(f"Failed {failed}, see {out}")
    print(f"PASS {len(commands)} WebEngineCore API objects")


if __name__ == "__main__":
    main()
