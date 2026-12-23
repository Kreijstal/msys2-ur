"""Export the MinGW Ninja link inputs for the final Qt CMake link."""

import argparse
import re
import subprocess
import sys
from pathlib import Path, PureWindowsPath

if not Path(__file__).with_name("QtWebEngineNinjaGraph.py").is_file():
    # In makepkg the pinned parser is fetched into srcdir alongside this file.
    sys.path.insert(
        0, str(Path(__file__).resolve().parents[3] / "mingw-w64-qt6-webengine")
    )
import QtWebEngineNinjaGraph as graph

TARGETS = ("QtWebEngineCore", "convert_dict")
EXPECTED = (
    "-Wl,--whole-archive ${in} ${solibs} -Wl,--no-whole-archive "
    "-Wl,--start-group ${libs} ${rlibs} -Wl,--end-group"
)


def verify_toolchain(out):
    # This file can exceed 100 MB. Only the solink rule matters here.
    with (out / "toolchain.ninja").open(encoding="utf-8") as manifest:
        for line in manifest:
            if line == "rule solink\n":
                for setting in manifest:
                    if not setting.startswith("  "):
                        break
                    if setting == "  rspfile_content = " + EXPECTED + "\n":
                        return
                break
    raise ValueError("Unexpected MinGW shared-library link rule")


def absolute(path, out):
    if any(c in path for c in ('"', "\n", "\r", "$")):
        raise ValueError(f"Unresolved link input {path!r}")
    if PureWindowsPath(path).is_absolute():
        return PureWindowsPath(path).as_posix()
    return (out / path).absolute().as_posix()


def tokens(edge, key):
    return [graph.unescape(x) for x in graph.split_tokens(edge.variables.get(key, ""))]


def write_response(out, name, args):
    if any(any(c in arg for c in ('"', "\n", "\r", "$")) for arg in args):
        raise ValueError(f"Unresolved response entry for {name}")
    (out / f"{name}.rsp").write_text(
        "".join(f'"{arg}"\n' for arg in args), encoding="utf-8"
    )


def export(out, target):
    edges = []
    graph.parse_manifest(out / "obj/qtcore" / (target + ".ninja"), edges, {}, out)
    [edge] = [e for e in edges if e.rule == "solink"]
    if "./" + target + ".dll" not in edge.outputs:
        raise ValueError(f"Unexpected output for {target}")
    objects = [absolute(p, out) for p in edge.inputs if p.endswith(".o")]
    archives = [absolute(p, out) for p in edge.inputs if p.endswith(".a")]
    if not objects or not archives or len(objects) + len(archives) != len(edge.inputs):
        raise ValueError(f"Unexpected explicit link inputs for {target}")
    if tokens(edge, "solibs"):
        raise ValueError("Unexpected solibs on the MinGW toolchain")
    libraries = []
    for lib in tokens(edge, "libs") + tokens(edge, "rlibs"):
        if lib.startswith("-l"):
            # CMake invokes g++ directly, bypassing Chromium's MinGW wrapper.
            # Turn MSVC library names such as -ld3d11.lib into -ld3d11.
            libraries.append(lib.removesuffix(".lib"))
        elif lib.endswith((".dll.a", ".rlib", ".a")):
            libraries.append(absolute(lib, out))
        else:
            raise ValueError(f"Unexpected library {lib}")
    names = {PureWindowsPath(p).name for p in archives + libraries}
    for lib in names:
        if lib in ("libv8_monolith.a", "-lv8_monolith") or re.search(
            r"-c(?!160\.)\d+\.dll\.a$", lib
        ):
            raise ValueError(f"Incompatible engine dependency {lib}")
    if target == "QtWebEngineCore":
        for name in (
            "base",
            "ipc",
            "mojo_core_embedder",
            "v8",
            "v8_libplatform",
            "v8_libbase",
            "v8_libperfetto",
        ):
            if f"lib{name}-c160.dll.a" not in names:
                raise ValueError(f"Missing shared {name} in the Qt link")
    ldflags = tokens(edge, "ldflags")
    dirs = ["-L" + absolute(s[2:], out) for s in ldflags if s.startswith("-L")]
    flags = [s for s in ldflags if not s.startswith("-L")]
    write_response(out, target + "_objects", objects)
    write_response(out, target + "_archives", archives)
    write_response(out, target + "_ldir", dirs)
    write_response(out, target + "_lflags", flags)
    write_response(out, target + "_libs", libraries)
    # Build exactly the same prerequisites as the GN link. CMake supplies
    # Qt-specific objects and performs the final link in the parent build.
    line = ["build", target + ".stamp:", "qt_stamp"]
    for marker, group in (
        ("", edge.inputs),
        ("|", edge.implicit),
        ("||", edge.order_only),
    ):
        if group:
            if marker:
                line.append(marker)
            line.extend(graph.escape(p) for p in group)
    print(
        f"{target} uses {len(objects)} objects, {len(archives)} archives, {len(libraries)} libraries"
    )
    return " ".join(line)


def verify_inputs(out, target):
    def inputs(*args):
        return set(
            subprocess.check_output(
                ["ninja", "-C", str(out), *args], text=True, encoding="utf-8"
            ).splitlines()
        )

    # Unqualified convert_dict resolves to Chromium's standalone executable.
    original = inputs("-t", "inputs", "qtcore:" + target)
    original.remove(target + ".dll.TOC")
    exported = inputs("-f", "qt.ninja", "-t", "inputs", target + ".stamp")
    if exported != original:
        raise ValueError(f"{target} changed inputs: {sorted(original ^ exported)[:8]}")
    print(f"{target} matched all {len(original)} Ninja inputs")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument(
        "--check", action="store_true", help="Compare stamp inputs with GN"
    )
    args = parser.parse_args()
    out = args.out.resolve()
    verify_toolchain(out)
    lines = ["include build.ninja", "rule qt_stamp", "  command = cmake -E touch $out"]
    for target in TARGETS:
        lines.append(export(out, target))
    (out / "qt.ninja").write_text("\n".join(lines) + "\n", encoding="utf-8")
    if args.check:
        for target in TARGETS:
            verify_inputs(out, target)


if __name__ == "__main__":
    main()
