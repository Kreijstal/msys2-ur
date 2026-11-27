#!/usr/bin/env python3
"""Fail unless a consumer tree compiles the SDK's headers exactly as the SDK did."""

import argparse
import hashlib
import json
import pathlib
import subprocess
import sys


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", type=pathlib.Path, required=True)
    parser.add_argument("--source", type=pathlib.Path, required=True)
    parser.add_argument("--out", type=pathlib.Path, required=True)
    # Generated files that only carry the consumer's own version or date.
    parser.add_argument("--allow", action="append", default=[])
    args = parser.parse_args()
    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))

    # Generated headers only exist once their actions ran.
    targets = [f"gen/{p}" for p in manifest["generated"]]
    for i in range(0, len(targets), 200):
        run = subprocess.run(["ninja", "-C", str(args.out), *targets[i:i + 200]],
                             capture_output=True, text=True)
        if run.returncode:
            sys.exit(run.stdout[-4000:] + "ninja failed generating SDK headers")

    bad = [f"source {p}" for p, h in manifest["sources"].items()
           if digest(args.source / p) != h]
    bad += [f"generated {p}" for p, h in manifest["generated"].items()
            if p not in args.allow and digest(args.out / "gen" / p) != h]
    for line in bad:
        print(f"mismatch: {line}")
    print(f"{len(bad)} mismatches in {len(manifest['sources'])} sources and "
          f"{len(manifest['generated'])} generated files")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
