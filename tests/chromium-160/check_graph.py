"""Audit Ninja's actual inputs and resolved GN settings for each c160 consumer."""

import argparse
import json
import re
import subprocess
from pathlib import Path, PurePosixPath

TARGETS = {"chromium": "chrome", "electron": "electron", "qt": "QtWebEngineCore"}
LINKS = {
    "chrome": "chrome/chrome_dll.ninja",
    "electron": "electron/electron_app.ninja",
    "QtWebEngineCore": "qtcore/QtWebEngineCore.ninja",
    "qt_url_probe": "qt_url_probe/qt_url_probe.ninja",
}
REQUIRED = {
    "libbase-c160.dll.a",
    "libipc-c160.dll.a",
    "libmojo_core_embedder-c160.dll.a",
    "libv8-c160.dll.a",
    "libv8_libbase-c160.dll.a",
    "libv8_libperfetto-c160.dll.a",
    "libv8_libplatform-c160.dll.a",
}


def check_inputs(inputs):
    paths = {
        line.strip().strip("'\"").replace("\\", "/") for line in inputs.splitlines()
    }
    missing = REQUIRED - {PurePosixPath(path).name for path in paths}
    if missing:
        raise ValueError(f"missing shared libraries {sorted(missing)}")
    for path in sorted(paths):
        if re.search(
            r"(?:^|/)(?:v8/(?:src/|include/(?!js_protocol))|third_party/electron_node/deps/v8/(?!tools/))",
            path,
        ):
            raise ValueError(f"private engine input {path}")
        if re.search(
            r"(?:^|/)libv8_monolith\.a$|(?:^|/)lib\w+-c(?!160\.)\d+\.dll(?:\.a)?$", path
        ):
            raise ValueError(f"wrong engine generation or linkage {path}")
        if re.search(
            r"(?:^|/)(?:vk_swiftshader\.dll|vk_swiftshader_icd\.json|vulkan-1\.dll)$",
            path,
        ):
            raise ValueError(f"private Vulkan payload {path}")


def check_link(rule):
    # A host tool can bring in an import library without the application
    # linking it. Inspect the final link edge separately from the input tree.
    lines = re.findall(r"^  libs = (.*)$", rule, re.MULTILINE)
    if len(lines) != 1:
        raise ValueError("expected one final link command")
    libraries = set(re.findall(r"lib\w+-c\d+\.dll\.a", lines[0]))
    check_inputs("\n".join(libraries))
    if "libv8_monolith.a" in lines[0] or "-lv8_monolith" in lines[0]:
        raise ValueError("static V8 in final link")
    return libraries


def check_flags(sdk, expected):
    for name in ("flags", "public_defines", "private_defines", "disabled_defines"):
        lhs, rhs = sdk[name], expected[name]
        if name == "flags":
            if lhs != rhs:
                delta = sorted(
                    k for k in lhs.keys() | rhs.keys() if lhs.get(k) != rhs.get(k)
                )
                raise ValueError(f"consumer V8 flags differ {delta}")
        else:
            delta = set(lhs) ^ set(rhs)
            if name == "private_defines":
                delta.discard("V8_TLS_USED_IN_LIBRARY")
            if delta:
                raise ValueError(f"consumer {name} differ {sorted(delta)}")
    if expected["flags"]["v8_embedder_data_array_size"] != 40:
        raise ValueError("Node requires embedder slot 39")
    if expected["flags"]["v8_embedder_string"] != "-electron.27ffcd7390799f67":
        raise ValueError("unexpected Electron patch fingerprint")
    if expected["runtime"] != "ucrt64":
        raise ValueError("unexpected Windows runtime")
    if (
        expected["version"] != "16.0.141.27"
        or expected["revision"] != "0270a46d728e10b4a1c09f079da0fcf6b4bd2ff8"
    ):
        raise ValueError("unexpected Chromium 160 V8 revision")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--v8-config", type=Path, required=True, help="producer v8-sdk-config.json"
    )
    for name in TARGETS:
        parser.add_argument(
            "--" + name, type=Path, required=True, help="GN output directory"
        )
    parser.add_argument("--qt-probe", type=Path, help="also validate the Qt URL test")
    args = parser.parse_args()
    sdk = json.loads(args.v8_config.read_text())
    targets = dict(TARGETS)
    if args.qt_probe:
        targets["qt_probe"] = "qt_url_probe"
    baseline = None
    for name, target in targets.items():
        out = getattr(args, name)
        expected = json.loads((out / "gen/v8/system-v8-expected.json").read_text())
        check_flags(sdk, expected)
        inputs = subprocess.check_output(
            ["ninja", "-C", str(out), "-t", "inputs", target], text=True
        )
        check_inputs(inputs)
        linked = check_link((out / "obj" / LINKS[target]).read_text(encoding="utf-8"))
        if baseline is None:
            baseline = linked
        elif target != "qt_url_probe" and linked != baseline:
            raise ValueError(
                f"{target} shared import set differs {sorted(linked ^ baseline)}"
            )
        print(
            f"PASS {target} shares V8, base, IPC and Mojo ({len(sdk['flags'])} flags, "
            f"{len(linked)} c160 imports)"
        )


if __name__ == "__main__":
    main()
