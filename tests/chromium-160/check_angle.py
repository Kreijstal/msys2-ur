"""Use a consumer's ANGLE objects to load the packaged UCRT64 SwiftShader ICD."""

import argparse
import os
import shlex
import shutil
import subprocess
import tempfile
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("product", choices=("chromium", "electron", "qt"))
    parser.add_argument("out", type=Path, help="consumer GN output directory")
    args = parser.parse_args()
    out = args.out.resolve()
    angle = Path("obj/third_party/angle")
    vk = angle / "src/common/vulkan"
    objects = [
        vk / "angle_libvulkan_loader/libvulkan_loader.o",
        vk / "angle_vulkan_icd/vulkan_icd.o",
    ]
    # Build exactly the objects in the archive. Its GN order-only link
    # dependencies pull in hundreds of unrelated Perfetto compilations.
    archive = angle / "libangle_common.a"
    rules = (out / angle / "angle_common.ninja").read_text().splitlines()
    edge = next(
        line for line in rules if line.startswith(f"build {archive.as_posix()}: alink ")
    )
    members = edge.partition(" |")[0].split()[3:]
    if not members or not all(item.endswith(".o") for item in members):
        raise ValueError(f"Unexpected ANGLE archive inputs {members}")
    ninja = ["ninja", "-C", out]
    if args.product == "qt" and (out / "qt.ninja").exists():
        ninja += ["-f", "qt.ninja"]
    subprocess.run(
        [*ninja, "-j1", *(obj.as_posix() for obj in objects), *members], check=True
    )
    rules = (out / vk / "angle_vulkan_icd.ninja").read_text().splitlines()
    flags = []
    for key in ("defines", "include_dirs", "cflags", "cflags_cc"):
        line = next(line for line in rules if line.startswith(key + " = "))
        flags.extend(shlex.split(line.split(" = ", 1)[1].replace("$:", ":")))
    prefix = Path(shutil.which("g++")).resolve().parents[1]
    with tempfile.TemporaryDirectory(prefix="ANGLE test ") as directory:
        root = Path(directory)
        for path in (
            "bin/vulkan-1.dll",
            "bin/vk_swiftshader.dll",
            "share/vulkan/icd.d/vk_swiftshader_icd.json",
        ):
            (root / path).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(prefix / path, root / path)
        location = root / "bin" if args.product == "qt" else root / "lib" / args.product
        location.mkdir(parents=True, exist_ok=True)
        exe = location / "angle-probe.exe"
        source = Path(__file__).resolve().with_name("angle-probe.cc")
        common = root / archive.name
        subprocess.run(["ar", "rcs", common, *members], cwd=out, check=True)
        subprocess.run(
            ["g++", *flags, "-O0", "-municode", source, *objects, common, "-o", exe],
            cwd=out,
            check=True,
        )
        env = os.environ.copy()
        for name in ("VK_DRIVER_FILES", "VK_ICD_FILENAMES", "VK_ADD_DRIVER_FILES"):
            env.pop(name, None)
        subprocess.run([exe, root], cwd=out, env=env, check=True, timeout=60)
    print(f"PASS {args.product} Vulkan loader and SwiftShader")


if __name__ == "__main__":
    main()
