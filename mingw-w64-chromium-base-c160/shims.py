#!/usr/bin/env python3
"""Replace bundled library headers with Chromium's shims for the system headers.

Many sources include third_party/<library>/<header>. The source root precedes
the shim directories, so the bundled header would win over the system one and
could declare a different ABI than the DLL has.
"""

import argparse
import os
import pathlib
import shlex
import subprocess

parser = argparse.ArgumentParser()
parser.add_argument("--source", type=pathlib.Path, required=True)
parser.add_argument("--out", type=pathlib.Path, required=True)
args = parser.parse_args()
ninja = ["ninja", *shlex.split(os.environ.get("NINJAFLAGS", "")), "-C", str(args.out)]

listing = subprocess.run(["ninja", "-C", str(args.out), "-t", "targets", "all"],
                         capture_output=True, text=True, check=True).stdout
shims = sorted({line.split(":")[0] for line in listing.splitlines()
                if line.startswith("gen/shim_headers/")})
if not shims:
    raise SystemExit("no shim headers in the build")
for i in range(0, len(shims), 200):
    subprocess.run([*ninja, *shims[i:i + 200]], check=True, stdout=subprocess.DEVNULL)

replaced = 0
for shim in shims:
    # gen/shim_headers/<target>/<path from the source root>
    header = args.source / shim.split("/", 3)[3]
    text = (args.out / shim).read_bytes()
    # Unchanged files keep their time stamps, so a resumed build stays small.
    if header.is_file() and header.read_bytes() != text:
        header.write_bytes(text)
        replaced += 1
print(f"replaced {replaced} bundled headers, {len(shims)} shims")
