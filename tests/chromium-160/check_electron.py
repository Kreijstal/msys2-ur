"""Validate Electron 46 resources, Node configuration and frontend objects."""

import argparse
import json
import os
import shlex
import subprocess
import tempfile
from pathlib import Path, PurePosixPath

from check_graph import installed_libraries
from check_objects import check_electron_startup

ELECTRON = "gen/electron/"
NODE = "gen/third_party/electron_node/"
REQUIRED = {
    ELECTRON + "electron_version.h",
    ELECTRON + "fuses.cc",
    ELECTRON + "electron_resources.pak",
    ELECTRON + "shell/common/api/api.mojom.h",
    ELECTRON + "js/default_app/electron/default_app/main.js",
    ELECTRON + "preload_realm/v8_preload_realm_global_scope.cc",
    NODE + "config.gypi",
    NODE + "src/node/inspector/protocol/NodeRuntime.h",
    NODE + "src/node/inspector/protocol/Protocol.h",
}


def generated(inputs):
    paths = {line.strip().replace("\\", "/") for line in inputs.splitlines()}
    missing = REQUIRED - paths
    if missing:
        raise ValueError(f"Missing generator targets {sorted(missing)}")
    if any(p.endswith("/electron_lib/electron_smooth_round_rect.o") for p in paths):
        raise ValueError("Electron duplicates Blink's smooth rectangle implementation")
    if not any(
        p.endswith("/electron/shell/renderer/electron_smooth_round_rect.cc")
        for p in paths
    ):
        raise ValueError("Missing Blink smooth rectangle source")
    return sorted(
        p
        for p in paths
        if (p.startswith(ELECTRON) and p.endswith((".cc", ".h", ".js", ".pak")))
        or (p.startswith(NODE + "src/") and p.endswith(".h"))
        or p == NODE + "config.gypi"
    )


def check_config(config, features):
    required = {
        "clang": 0,
        "llvm_version": 0,
        "shlib_suffix": "dll",
        "node_module_version": 154,
        "node_use_node_snapshot": "false",
        "node_use_node_code_cache": "false",
    }
    for key in (
        "v8_enable_pointer_compression",
        "v8_enable_pointer_compression_shared_cage",
        "v8_enable_sandbox",
        "v8_enable_javascript_promise_hooks",
    ):
        if features.get(key) is not True:
            raise ValueError(f"Missing V8 feature {key}")
        required[key] = 1
    for key, value in required.items():
        if config["variables"].get(key) != value:
            raise ValueError(f"Wrong Node configuration for {key}")


def frontend_objects(inputs):
    files = []
    for path in inputs.splitlines():
        if not path.startswith("obj/electron/") or not path.endswith(".o"):
            continue
        if path.endswith(".rc.o"):
            continue
        if ".." in PurePosixPath(path).parts or "\\" in path or '"' in path:
            raise ValueError(f"Unexpected Electron object path {path}")
        files.append(path)
    if not files or len(files) != len(set(files)):
        raise ValueError("Missing or repeated Electron objects")
    return sorted(files)


def external_symbols(raw):
    # A COFF relocatable link can retain undefined records for COMDAT
    # functions it also defines. Match the exact linker names before
    # demangling to distinguish constructor variants and overloads.
    defined, undefined = set(), set()
    for line in raw.splitlines():
        fields = line.split()
        if len(fields) == 2 and fields[0] == "U":
            undefined.add(fields[1])
        elif len(fields) == 3:
            defined.add(fields[2])
    return sorted(undefined - defined)


def check_frontend(symbols, unresolved):
    check_electron_startup(symbols)
    for symbol in (
        "electron::ElectronBrowserClient::ElectronBrowserClient(",
        "electron::ElectronRendererClient::ElectronRendererClient(",
        "electron::api::BrowserWindow::BrowserWindow(",
        "electron::SerializedValue::SerializedValue(",
        "electron::mojom::ElectronApiIPCProxy::Invoke(",
        "node::mojom::NodeServiceProxy::Initialize(",
        "ImpressionEvent::ImpressionEvent()",
        "IsWindowSharingBlockedByDataProtection(",
        "SpellingRequest::CombineResults(",
        "printing::PrintJob::StartPrinting()",
    ):
        if f" T {symbol}" not in symbols:
            raise ValueError(f"Missing Electron frontend definition {symbol}")
    for symbol in unresolved:
        if symbol.startswith(("electron::", "gin_helper::", "asar::", "node::mojom::")):
            raise ValueError(f"Unresolved Electron frontend symbol {symbol}")


def check_v8_references(names, demangled, provided):
    required = {
        raw for raw, symbol in zip(names, demangled, strict=True)
        if symbol.startswith("v8::")
    }
    if not any(name.startswith("__imp_") for name in required):
        raise ValueError("No direct V8 DLL imports in Electron frontend")
    if missing := required - provided:
        raise ValueError(f"V8 SDK does not provide {sorted(missing)}")
    print(f"PASS {len(required)} Electron V8 references in c160 import libraries")


def link_frontend(root, files, prefix):
    # Use paths relative to the output directory so distinct objects with
    # the same basename survive. Keep the command below the Windows limit.
    for name in files:
        if not (root / name).is_file():
            raise ValueError(f"Build {name} before checking the frontend")
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        response = Path(tmp) / "objects.rsp"
        response.write_text("".join(f'"{name}"\n' for name in files), encoding="utf-8")
        linked = Path(tmp) / "frontend.o"
        subprocess.run(
            ["ld", "-r", "--oformat", "pe-bigobj-x86-64", "-o", linked, f"@{response}"],
            cwd=root, check=True,
        )
        raw = subprocess.check_output(["nm", "-g", linked], text=True)
        names = external_symbols(raw)
        # Strip the import prefix only for demangling. The exact COFF
        # reference must exist in the installed import library.
        undecorated = "\n".join(name.removeprefix("__imp_") for name in names)
        unresolved = subprocess.check_output(
            ["c++filt"], input=undecorated + "\n", text=True
        ).splitlines()
        symbols = subprocess.check_output(["nm", "-g", "-C", linked], text=True)
        check_frontend(symbols, unresolved)
        libraries = sorted(
            lib for lib in installed_libraries(prefix) if lib.name.startswith("libv8")
        )
        table = subprocess.check_output(["nm", "-g", "--defined-only", *libraries], text=True)
        provided = {p[2] for line in table.splitlines() if len(p := line.split()) == 3}
        check_v8_references(names, unresolved, provided)
    print(f"PASS Electron frontend partial link ({len(files)} objects)")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--js2c", action="store_true", help="also compile and run Node's js2c"
    )
    mode.add_argument(
        "--link-frontend", action="store_true",
        help="link the existing Electron objects without invoking any build rules",
    )
    parser.add_argument("--objects", type=Path, help="separate root containing obj/electron")
    parser.add_argument("--prefix", type=Path, help="installed UCRT64 prefix for --link-frontend")
    args = parser.parse_args()
    if args.link_frontend and not args.prefix:
        parser.error("--link-frontend requires --prefix")
    if (args.objects or args.prefix) and not args.link_frontend:
        parser.error("--objects and --prefix require --link-frontend")
    ninja = ["ninja", "-C", str(args.out)]
    inputs = subprocess.check_output([*ninja, "-t", "inputs", "electron"], text=True)
    if args.link_frontend:
        return link_frontend(
            (args.objects or args.out).resolve(), frontend_objects(inputs), args.prefix
        )
    targets = generated(inputs)
    if args.js2c:
        targets.append(NODE + "node_javascript.cc")
    flags = shlex.split(os.environ.get("NINJAFLAGS", "-j2"))
    for offset in range(0, len(targets), 100):
        subprocess.run([*ninja, *flags, *targets[offset : offset + 100]], check=True)
    for name in targets:
        path = args.out / name
        if not path.is_file() or (name in REQUIRED and not path.stat().st_size):
            raise ValueError(f"Missing output {name}")
    header = (args.out / ELECTRON / "electron_version.h").read_text()
    if '#define ELECTRON_VERSION_STRING "46.0.0-beta.6"' not in header:
        raise ValueError("Unexpected Electron version")
    check_config(
        json.loads((args.out / NODE / "config.gypi").read_text()),
        json.loads((args.out / "v8_features.json").read_text()),
    )
    print(f"PASS {len(targets)} generated Electron and Node files")


if __name__ == "__main__":
    main()
