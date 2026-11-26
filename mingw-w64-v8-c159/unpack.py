#!/usr/bin/env python3
"""Lay out a standalone V8 tree from the Chromium lite tarball (native Python,
avoids MSYS/native xz pipe stalls)."""
import argparse
from pathlib import Path, PurePosixPath
import shutil
import tarfile

# Chromium path prefix -> standalone V8 path, as V8's DEPS places them.
# V8 keeps its own BUILD.gn wrappers for the */src checkouts.
SELECTED = [("v8/", "")] + [(p, p) for p in (
    "build/",
    "tools/clang/",
    "tools/protoc_wrapper/",
    "third_party/abseil-cpp/",
    "third_party/jinja2/",
    "third_party/markupsafe/",
    "third_party/simdutf/",
    "third_party/perfetto/",
    "third_party/protobuf/",
    "third_party/jsoncpp/source/",
    "third_party/boringssl/src/",
    "third_party/dragonbox/src/",
    "third_party/fast_float/src/",
    "third_party/fp16/src/",
    "third_party/googletest/src/",
    "third_party/highway/src/",
    "third_party/llvm-libc/src/",
    "third_party/zlib/google/",
    # temporal_capi and its vendored crates.
    "third_party/rust/",
)]


def extract(root, archive_name, source_name):
    top = archive_name.removesuffix(".tar.xz").removesuffix("-lite") + "/"
    dest = root / source_name
    # A previous extraction leaves symlinks the tar filter cannot resolve.
    if dest.exists():
        shutil.rmtree(dest)
    count = 0
    with tarfile.open(root / archive_name, "r|xz") as archive:
        for member in archive:
            if not member.name.startswith(top):
                continue
            relative = member.name[len(top):]
            for prefix, target in SELECTED:
                if relative.startswith(prefix):
                    relative = target + relative[len(prefix):]
                    break
            else:
                continue
            if not relative:
                continue
            if ".." in PurePosixPath(relative).parts or relative.startswith("/"):
                raise ValueError(f"unsafe archive path: {member.name}")
            member.name = relative
            archive.extract(member, dest, filter="data")
            count += 1
    print(f"Extracted {count} V8 inputs", flush=True)


def assemble(root, source_name):
    source = root / source_name
    # System ICU and zlib replace the bundled libraries.
    for name in ("icu", "zlib"):
        output = source / "third_party" / name / "BUILD.gn"
        output.parent.mkdir(parents=True, exist_ok=True)
        if output.is_symlink() or output.is_file():
            output.unlink()
        shutil.copy2(root / (name + ".gn"), output)
    (source / "third_party/icu/config.gni").write_text(
        "icu_use_data_file = false\n"
        # Read by the ICU4X data crate.
        "icu_is_in_fuchsia = false\n"
        'icu_fuchsia_override_data_dir = ""\n')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--archive", required=True)
    parser.add_argument("--source-name", required=True)
    args = parser.parse_args()
    extract(args.cache, args.archive, args.source_name)
    assemble(args.cache, args.source_name)


if __name__ == "__main__":
    main()
