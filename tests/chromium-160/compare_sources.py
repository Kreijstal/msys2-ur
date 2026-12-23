"""Compare Chromium sources used by the three GN builds.

The default comparison expands selected jumbo actions. The full comparison
uses the transitive inputs of the application targets. Neither checks ABI.
"""

import argparse
import hashlib
import json
import re
import subprocess
from pathlib import Path

from check_graph import TARGETS as APPLICATIONS

TARGETS = (
    "url/url",
    "net/net",
    "content/browser/browser",
    "content/renderer/renderer",
    "third_party/blink/renderer/core/core",
    "third_party/blink/renderer/platform/platform",
    "third_party/blink/renderer/modules/modules",
)
PRODUCTS = ("chromium", "electron", "qt")
NATIVE = (".c", ".cc", ".cpp", ".cxx", ".asm", ".s", ".S", ".rs")
ENTRY_POINTS = {
    "chromium": "chrome/app/chrome_exe_main_win.cc",
    "electron": "electron/shell/app/electron_main_win.cc",
    "qt": "qtwebengine/browser/window_capture_win.cc",
}
SOURCE = re.compile(
    r"^(?:\.\./)+(?:chromium-160\.0\.8195\.45|"
    r"qtwebengine-[0-9a-f]{40}/src/3rdparty/chromium)/(.+)$"
)


def expand_jumbo(lines, files):
    remaining = set(files)
    for line in lines:
        if not line.startswith("build gen/") or "__jumbo_merge_" not in line:
            continue
        left, _, inputs = line.partition(" | ")
        outputs = set(left.split(": ", 1)[0].split()[1:])
        if not outputs.intersection(remaining):
            continue
        if not outputs <= remaining:
            raise ValueError(f"Incomplete jumbo group {min(outputs)}")
        remaining -= outputs
        sources = {p for p in inputs.split() if p.endswith((".cc", ".cpp", ".c"))}
        if not sources:
            raise ValueError(f"Missing jumbo sources {min(outputs)}")
        remaining.update(sources)
    if any(re.search(r"_jumbo_\d+\.cc$", f) for f in remaining):
        raise ValueError("Unresolved jumbo sources")
    return remaining


def scan(out):
    rules = {
        target: (out / "obj" / (target + ".ninja")).read_text(encoding="utf-8")
        for target in TARGETS
    }
    files = {
        target: set(re.findall(r"^build \S+\.o: (?:cc|cxx) (\S+)", rule, re.MULTILINE))
        for target, rule in rules.items()
    }
    with (out / "toolchain.ninja").open(encoding="utf-8") as f:
        groups = [
            line
            for line in f
            if line.startswith("build gen/") and "__jumbo_merge_" in line
        ]
    result = {}
    for target, paths in files.items():
        if not paths:
            raise ValueError(f"No compile rules in {target}")
        hashes = {}
        generated = []
        for path in expand_jumbo(groups, paths):
            if path.startswith("gen/"):
                generated.append(path)
                continue
            match = SOURCE.fullmatch(path)
            if not match:
                raise ValueError(f"Unrecognized source {path}")
            hashes[match[1]] = hashlib.sha256((out / path).read_bytes()).hexdigest()
        result[target] = (hashes, sorted(generated))
    return result


def compare(inputs):
    paths = set().union(*inputs.values())
    changed = {}
    for path in sorted(paths):
        values = {name: hashes.get(path) for name, hashes in inputs.items()}
        if len(set(values.values())) > 1:
            changed[path] = values
    return {"identical": len(paths) - len(changed), "differences": changed}


def inventory(out, product, inputs):
    """Keep paths relative to the Chromium checkout, including product patches."""
    roots = [
        p.removesuffix("chrome/VERSION") for p in inputs if p.endswith("/chrome/VERSION")
    ]
    if len(roots) != 1:
        raise ValueError(f"{product}: expected one chrome/VERSION input")
    root = roots[0]
    version = (out / root / "chrome/VERSION").read_text().splitlines()
    if version != ["MAJOR=160", "MINOR=0", "BUILD=8195", "PATCH=45"]:
        raise ValueError(f"{product}: expected Chromium 160.0.8195.45")
    hashes = {}
    for path in inputs:
        if not path.startswith(root) or not path.endswith(NATIVE):
            continue
        name = path.removeprefix(root)
        if ".." in name.split("/") or name in hashes:
            raise ValueError(f"{product}: ambiguous input {path}")
        hashes[name] = hashlib.sha256((out / path).read_bytes()).hexdigest()
    if ENTRY_POINTS[product] not in hashes:
        raise ValueError(f"{product}: missing {ENTRY_POINTS[product]}")
    return hashes


def full_report(inputs):
    # Hash the paths as well as their contents. An input dropped by just one
    # product must change the fingerprint even if the remaining copies match.
    encoded = json.dumps(inputs, sort_keys=True, separators=(",", ":")).encode()
    common = set.intersection(*(set(inputs[p]) for p in PRODUCTS))
    if not common:
        raise ValueError("No common Chromium source inputs")
    differences = {}
    for path in sorted(set.union(*(set(inputs[p]) for p in PRODUCTS))):
        copies = {p: inputs[p][path] for p in PRODUCTS if path in inputs[p]}
        if len(set(copies.values())) > 1:
            differences[path] = copies
    return {
        "sha256": hashlib.sha256(encoded).hexdigest(),
        "counts": {p: len(inputs[p]) for p in PRODUCTS},
        "common": len(common),
        "identical": len(common - differences.keys()),
        "differences": differences,
        "inputs": inputs,
    }


def audit(args):
    inputs = {}
    for product in PRODUCTS:
        out = getattr(args, product)
        paths = subprocess.check_output(
            ["ninja", "-C", str(out), "-t", "inputs", APPLICATIONS[product]],
            text=True,
        ).splitlines()
        inputs[product] = inventory(out, product, paths)
        print(product, len(inputs[product]), "native source inputs")
    report = full_report(inputs)
    args.report.write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(report["identical"], "identical of", report["common"], "common paths")
    print(len(report["differences"]), "paths differ across two or more products")
    print("Source SHA-256", report["sha256"])
    if args.expect and args.expect != report["sha256"]:
        raise SystemExit(f"Source inputs changed, inspect {args.report}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in PRODUCTS:
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument(
        "--all-inputs", action="store_true",
        help="Compare native sources in all three application graphs",
    )
    parser.add_argument("--expect", help="Required SHA-256 of the full source inventory")
    args = parser.parse_args()
    if args.all_inputs:
        return audit(args)
    if args.expect:
        parser.error("--expect requires --all-inputs")
    inputs = {name: scan(getattr(args, name)) for name in PRODUCTS}
    report = {}
    for target in TARGETS:
        summary = compare({name: data[target][0] for name, data in inputs.items()})
        summary["generated_excluded"] = {
            name: data[target][1] for name, data in inputs.items()
        }
        report[target] = summary
        print(
            target,
            summary["identical"],
            "identical,",
            len(summary["differences"]),
            "different or absent",
        )
    args.report.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
