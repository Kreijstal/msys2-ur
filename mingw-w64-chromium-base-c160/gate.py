#!/usr/bin/env python3
"""Fail unless a consumer tree compiles the SDK's headers exactly as the SDK did."""

import argparse
import hashlib
import json
import os
import pathlib
import shlex
import subprocess
import sys


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None


def check_identity(manifest, source):
    version = dict(line.split("=", 1) for line in
                   (source / "chrome/VERSION").read_text().splitlines())
    actual = ".".join(version[key] for key in ("MAJOR", "MINOR", "BUILD", "PATCH"))
    if actual != "160.0.8195.45" or manifest.get("chromium_version") != actual:
        raise ValueError(f"incompatible Chromium version for {actual}")
    if manifest.get("slot") != "c160":
        raise ValueError("expected the c160 base SDK")
    if manifest.get("vendor_sha256") != "5dcc1a13bd6516c1b6ffe3d7f564608becab215816cb22b8a5288fee1c103524":
        raise ValueError("base SDK source archive mismatch")
    if not manifest.get("sources") or not manifest.get("generated"):
        raise ValueError("base SDK is missing its compiled inputs")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", type=pathlib.Path, required=True)
    parser.add_argument("--source", type=pathlib.Path, required=True)
    parser.add_argument("--out", type=pathlib.Path, required=True)
    # Generated files that only carry the consumer's own version or date.
    parser.add_argument("--allow", action="append", default=[])
    args = parser.parse_args()
    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    check_identity(manifest, args.source)
    flags = shlex.split(os.environ.get("NINJAFLAGS", ""))

    # Generated headers only exist once their actions ran.
    targets = [f"gen/{p}" for p in manifest["generated"]]
    for i in range(0, len(targets), 200):
        run = subprocess.run(["ninja", *flags, "-C", str(args.out), *targets[i:i + 200]],
                             capture_output=True, text=True, check=False)
        if run.returncode:
            sys.exit((run.stdout + run.stderr)[-4000:] + "ninja failed generating SDK headers")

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
