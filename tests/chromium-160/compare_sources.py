"""Compare direct C++ inputs for selected targets across the three GN builds.

Expand jumbo actions before comparing. Source equality alone says nothing
about generated headers, include paths or whether an object can be reused.
"""

import argparse
import hashlib
import json
import re
from pathlib import Path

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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in PRODUCTS:
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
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
