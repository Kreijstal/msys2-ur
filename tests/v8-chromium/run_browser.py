#!/usr/bin/env python3
"""Exercise packaged Chromium's software WebGL and AV1 codecs on a local page."""
import argparse
import json
import os
import re
import subprocess
import tempfile
import time
from contextlib import closing, suppress
from pathlib import Path

from check_modules import check_processes
from run_tracing import CDP, get_json, loaded_modules


def check_dlls(browser, executable, system_bin, slot):
    processes = browser.call("SystemInfo.getProcessInfo")["processInfo"]
    if slot:
        roles = {
            role: next(p["id"] for p in processes if p["type"] == role)
            for role in ("browser", "renderer", "GPU")
        }
        check_processes(roles, system_bin, slot)
    gpu = next(p for p in processes if p["type"] == "GPU")
    modules = loaded_modules(gpu["id"])
    for name in ("vk_swiftshader.dll", "vulkan-1.dll"):
        loaded = modules.get(name)
        expected = executable.parents[2] / "bin" / name
        if not loaded or Path(loaded).resolve() != expected.resolve(strict=True):
            raise ValueError(f"GPU loaded {loaded}, expected {expected}")
        print(f"GPU loaded {loaded}")
    if slot == "c160":
        return  # check_processes already checked both system codecs.
    renderer = next(p for p in processes if p["type"] == "renderer")
    modules = loaded_modules(renderer["id"])
    codec = next((path for name, path in modules.items()
                  if re.fullmatch(r"libaom(-[0-9]+)?\.dll", name)), None)
    if not codec or not Path(codec).parent.samefile(system_bin):
        raise ValueError(f"Renderer loaded {codec}, expected libaom in {system_bin}")
    print(f"Renderer loaded {codec}")


def exercise(executable, system_bin, profile, slot):
    command = [
        str(executable), "--headless", "--no-first-run",
        "--no-default-browser-check", "--disable-background-networking",
        "--user-data-dir=" + profile, "--remote-debugging-port=0",
        "--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader",
        "about:blank",
    ]
    env = os.environ.copy()
    for key in ("VK_DRIVER_FILES", "VK_ICD_FILENAMES", "VK_ADD_DRIVER_FILES"):
        env.pop(key, None)
    process = subprocess.Popen(command, cwd=executable.parent, env=env)
    browser = None
    try:
        active = Path(profile) / "DevToolsActivePort"
        deadline = time.monotonic() + 30
        while not active.exists():
            if process.poll() is not None or time.monotonic() > deadline:
                raise RuntimeError("Chromium failed to start DevTools")
            time.sleep(0.1)
        port = int(active.read_text().splitlines()[0])
        browser = CDP(get_json(port, "/json/version")["webSocketDebuggerUrl"])
        version = browser.call("Browser.getVersion")["product"]
        print(version)
        if slot and not version.startswith(f"Chrome/{slot[1:]}."):
            raise ValueError(f"Expected {slot}, got {version}")
        target = next(t for t in get_json(port, "/json/list") if t["type"] == "page")
        with closing(CDP(target["webSocketDebuggerUrl"])) as page:
            page.call("Page.enable")
            fixture = Path(__file__).with_name("browser.html").resolve().as_uri()
            page.call("Page.navigate", {"url": fixture})
            page.wait("Page.loadEventFired")
            reply = page.call("Runtime.evaluate", {
                "expression": "probe()", "awaitPromise": True, "returnByValue": True,
            })
            if "exceptionDetails" in reply:
                details = reply["exceptionDetails"]
                raise ValueError(details.get("exception", {}).get("description", details["text"]))
            report = reply["result"]["value"]
            if report["av1"]["frames"] != 1 or not report["webgl"] or not report["webgl2"]:
                raise ValueError(report)
            print(json.dumps(report))
            if os.name == "nt":
                check_dlls(browser, executable, system_bin, slot)
    finally:
        if browser:
            with suppress(Exception):
                browser.call("Browser.close")
            browser.close()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("executable", type=Path)
    parser.add_argument("--system-bin", type=Path, help="UCRT64 bin directory for staged tests")
    parser.add_argument("--slot", help="Require a specific shared SDK, e.g. c160")
    args = parser.parse_args()
    if args.slot and os.name != "nt":
        parser.error("--slot checks Windows modules and requires Windows")
    executable = args.executable.resolve(strict=True)
    system_bin = args.system_bin or executable.parents[2] / "bin"
    with tempfile.TemporaryDirectory(prefix="chromium-test-") as profile:
        exercise(executable, system_bin, profile, args.slot)
    print("PASS WebGL 1, WebGL 2 and AV1 encode/decode")


if __name__ == "__main__":
    main()
