"""Generate and validate Electron 46 resources and Node's actual configuration."""

import argparse
import json
import os
import shlex
import subprocess
from pathlib import Path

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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument(
        "--js2c", action="store_true", help="also compile and run Node's js2c"
    )
    args = parser.parse_args()
    ninja = ["ninja", "-C", str(args.out)]
    inputs = subprocess.check_output([*ninja, "-t", "inputs", "electron"], text=True)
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
