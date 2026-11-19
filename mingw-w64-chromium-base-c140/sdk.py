#!/usr/bin/env python3
"""Install the shared base/mojo/ipc layer and describe it in a manifest."""

import argparse
import hashlib
import json
import pathlib
import re
import shutil
import subprocess

SOLINK = re.compile(r'^build (\./)?(?P<dll>[^ :$]+\.dll) [^\n]*?: solink(?P<inputs>[^\n]*)',
                    re.M)


def object_target(path):
    """obj/<dir>/<target>/x.o or obj/<dir>/lib<target>.a as a GN label."""
    parts = pathlib.PurePosixPath(path).parts
    if parts[0] != "obj":
        return None
    if path.endswith(".o"):
        return f"//{'/'.join(parts[1:-2])}:{parts[-2]}"
    if path.endswith(".a") and not path.endswith(".dll.a"):
        return f"//{'/'.join(parts[1:-1])}:{parts[-1][3:-2]}"
    return None


def shared_libraries(out, target):
    """Map each GN label linked into `target` to its DLL and import lib."""
    inputs = subprocess.run(["ninja", "-C", str(out), "-t", "inputs", target],
                            check=True, capture_output=True, text=True).stdout
    needed = {pathlib.PurePosixPath(p).name for p in inputs.split()}
    libs = {}
    for ninja in (out / "obj").rglob("*.ninja"):
        match = SOLINK.search(ninja.read_text(encoding="utf-8", errors="replace"))
        if not match:
            continue
        rel = ninja.relative_to(out / "obj").with_suffix("")
        label = f"//{rel.parent.as_posix()}:{rel.name}"
        dll = match.group("dll")
        if f"{dll}.TOC" not in needed:
            continue
        inputs = match.group("inputs").split("|")[0].split()
        contains = sorted({t for t in map(object_target, inputs) if t})
        libs[label] = {"dll": dll, "implib": f"lib{dll}.a", "contains": contains}
    return dict(sorted(libs.items()))


def compiled_inputs(out, source):
    """Every source and generated file the shared objects were compiled from."""
    deps = subprocess.run(["ninja", "-C", str(out), "-t", "deps"], check=True,
                          capture_output=True, text=True).stdout
    root = source.resolve()
    files = {"source": set(), "gen": set()}
    for line in deps.splitlines():
        if not line.startswith("    "):
            continue
        path = (out / line.strip()).resolve()
        if path.is_relative_to(root):
            files["source"].add(path.relative_to(root).as_posix())
        elif path.is_relative_to((out / "gen").resolve()):
            files["gen"].add(path.relative_to((out / "gen").resolve()).as_posix())
    return files


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=pathlib.Path, required=True)
    parser.add_argument("--source", type=pathlib.Path, required=True)
    parser.add_argument("--dest", type=pathlib.Path, required=True)
    parser.add_argument("--target", required=True)
    parser.add_argument("--slot", required=True)
    parser.add_argument("--chromium-version", required=True)
    parser.add_argument("--vendor-sha256", required=True)
    args = parser.parse_args()

    libs = shared_libraries(args.out, args.target)
    sdk_libs = {label: lib for label, lib in libs.items()
                if not lib["dll"].startswith("libv8")}
    bindir = args.dest / "bin"
    libdir = args.dest / "lib" / f"chromium-{args.slot}"
    share = args.dest / "share" / f"chromium-base-{args.slot}"
    for directory in (bindir, libdir, share):
        directory.mkdir(parents=True, exist_ok=True)
    for lib in sdk_libs.values():
        shutil.copy2(args.out / lib["dll"], bindir)
        shutil.copy2(args.out / lib["implib"], libdir)

    inputs = compiled_inputs(args.out, args.source)
    manifest = {
        "slot": args.slot,
        "chromium_version": args.chromium_version,
        "vendor_sha256": args.vendor_sha256,
        "args": (args.out / "args.gn").read_text(encoding="utf-8"),
        "libraries": sdk_libs,
        "sources": {p: digest(args.source / p) for p in sorted(inputs["source"])},
        "generated": {p: digest(args.out / "gen" / p) for p in sorted(inputs["gen"])},
    }
    (share / "manifest.json").write_text(json.dumps(manifest, indent=1) + "\n",
                                          encoding="utf-8")


if __name__ == "__main__":
    main()
