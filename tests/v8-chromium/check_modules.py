"""Verify the shared UCRT64 SDK in live Chromium, Electron and Qt processes."""

import argparse
import re
from pathlib import Path

from run_tracing import loaded_modules

MEDIA_DLLS = (
    "libaom",
    "libdav1d",
    "avcodec",
    "avformat",
    "avutil",
    "libopus",
    "libflac",
    "liblcms2",
)


def check_version(slot, version):
    if slot == "c160":
        if version != "160.0.8195.45":
            raise ValueError(f"Expected Chromium 160.0.8195.45, got {version}")
    elif not version.startswith(f"{slot[1:]}."):
        raise ValueError(f"Expected {slot}, got Chromium {version}")


def verify(role, modules, system_bin, slot):
    if not re.fullmatch(r"c[0-9]+", slot):
        raise ValueError(f"Invalid Chromium slot {slot!r}")
    required = {
        f"{lib}-{slot}.dll" for lib in ("base", "ipc", "mojo_core_embedder", "libv8")
    }
    shared = {name for name in modules if re.search(r"-c[0-9]+\.dll$", name)}
    if missing := required - shared:
        raise ValueError(f"{role} missing {sorted(missing)}")
    for name in sorted(shared):
        path = Path(modules[name])
        expected = system_bin / name
        if not name.endswith(f"-{slot}.dll") or not path.samefile(expected):
            raise ValueError(f"{role} loaded {path}, expected {slot} from {system_bin}")
    if role == "renderer" and slot == "c160":
        verify_media(role, modules, system_bin)
    return len(shared)


def verify_media(role, modules, system_bin):
    verify_libraries(f"{role} codec", modules, system_bin, MEDIA_DLLS)


def verify_libraries(role, modules, system_bin, libraries):
    for library in libraries:
        matches = [
            name for name in modules
            if re.fullmatch(rf"{re.escape(library)}(-[0-9]+)?\.dll", name)
        ]
        if len(matches) != 1:
            raise ValueError(f"Expected one {role} {library}, got {matches}")
        name = matches[0]
        path = Path(modules[name])
        if not path.samefile(system_bin / name):
            raise ValueError(f"Private {role} {path}, expected {system_bin}")
        print(f"{role} loaded {path}")


def check_processes(processes, system_bin, slot):
    if len(set(processes.values())) != len(processes) or min(processes.values()) <= 0:
        raise ValueError(f"Expected separate live processes, got {processes}")
    snapshots = {}
    for role, pid in processes.items():
        snapshots[role] = loaded_modules(pid)
        count = verify(role, snapshots[role], system_bin, slot)
        print(f"PASS {role} PID {pid} loaded {count} {slot} DLLs from {system_bin}")
    return snapshots


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--system-bin", type=Path, required=True)
    parser.add_argument("--slot", required=True)
    parser.add_argument("--engine-version")
    parser.add_argument("--browser", type=int, required=True)
    parser.add_argument("--renderer", type=int, required=True)
    parser.add_argument("--gpu", type=int)
    args = parser.parse_args()
    if args.engine_version is not None:
        check_version(args.slot, args.engine_version)
    processes = {"browser": args.browser, "renderer": args.renderer}
    if args.gpu is not None:
        processes["GPU"] = args.gpu
    check_processes(processes, args.system_bin, args.slot)


if __name__ == "__main__":
    main()
