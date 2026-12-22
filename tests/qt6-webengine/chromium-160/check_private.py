"""Compile Qt's Chromium-facing sources using the MinGW GN rules."""

import argparse
import os
import re
import shlex
import subprocess
from pathlib import Path

SOURCES = (
    "cookie_monster_delegate_qt",
    "render_configuration",
    "render_frame_observer_qt",
    "web_channel_ipc_transport",
    "web_channel_ipc_transport_host",
    "web_engine_page_render_frame",
    "content_settings_observer_qt",
)


def commands(out, names):
    targets = [f"obj/qtcore/QtWebEngineCore/{name}.o" for name in names]
    lines = subprocess.check_output(
        ["ninja", "-C", str(out), "-t", "commands", "-s", *targets], text=True
    ).splitlines()
    result = {}
    for line in lines:
        command, marker, path = line.rpartition(" -o ")
        if not marker or path not in targets or " -c " not in command:
            raise ValueError(f"Unrecognized GN rule {line[-180:]}")
        name = Path(path).stem
        command, count = re.subn(rf" -MD -MF {re.escape(path)}\.d ", " ", command)
        if count != 1 or name in result:
            raise ValueError(f"Unexpected depfile or duplicate object for {name}")
        result[name] = command
    if result.keys() != set(names):
        raise ValueError(f"Missing GN compile rules for {set(names) - result.keys()}")
    return result


def generated_headers(out):
    with subprocess.Popen(
        ["ninja", "-C", str(out), "-t", "targets", "all"],
        text=True,
        stdout=subprocess.PIPE,
    ) as ninja:
        headers = {
            line.split(": ", 1)[0]
            for line in ninja.stdout
            if line.startswith("gen/") and (".h:" in line or ".inc:" in line)
        }
        if ninja.wait():
            raise ValueError("Cannot enumerate GN outputs")
    return headers


def missing(deps, headers):
    # -MG lists absent includes by spelling. Only request known Ninja
    # outputs. Other missing files must be diagnosed by the actual compile.
    return {
        "gen/" + name
        for name in deps.replace("\\\n", " ").split()
        if "gen/" + name in headers
    }


def prepare(out, entries):
    headers = generated_headers(out)
    flags = shlex.split(os.environ.get("NINJAFLAGS", "-j2"))
    generated = set()
    pending = entries
    while pending:
        batch, retry = set(), {}
        for name, command in pending.items():
            # An absent buildflag header can also cause preprocessing
            # diagnostics. GCC still emits the dependencies it has found.
            scan = subprocess.run(
                command + " -MM -MG",
                check=False,
                cwd=out,
                text=True,
                capture_output=True,
            )
            needed = missing(scan.stdout, headers) - generated
            if needed:
                batch.update(needed)
                retry[name] = command
        if not batch:
            break
        targets = sorted(batch)
        print(
            f"Generating {len(targets)} dependencies for {len(retry)} files", flush=True
        )
        for i in range(0, len(targets), 100):
            subprocess.run(
                ["ninja", "-C", str(out), *flags, *targets[i : i + 100]], check=True
            )
        generated.update(batch)
        pending = retry


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path, help="Qt core GN output directory on UCRT64")
    parser.add_argument("sources", nargs="*", help="Optional source basenames")
    args = parser.parse_args()
    names = args.sources or SOURCES
    if bad := set(names) - set(SOURCES):
        parser.error(f"Unknown sources {sorted(bad)}")
    out = args.out.resolve()
    dest = out / "private-check"
    dest.mkdir(exist_ok=True)
    entries = commands(out, names)
    prepare(out, entries)
    failed = []
    for name, command in entries.items():
        with (dest / f"{name}.log").open("w") as log:
            result = subprocess.run(
                command + f" -o private-check/{name}.o",
                check=False,
                cwd=out,
                stdout=log,
                stderr=subprocess.STDOUT,
            )
        if result.returncode:
            failed.append(name)
        print(name, result.returncode, flush=True)
    if failed:
        raise SystemExit(f"Failed {failed}, see {dest}")
    print(f"PASS {len(entries)} Chromium-facing WebEngineCore objects")


if __name__ == "__main__":
    main()
