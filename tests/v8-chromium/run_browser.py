#!/usr/bin/env python3
"""Exercise packaged Chromium's software WebGL and AV1 encoder on a local page."""
import argparse
import json
import os
import re
import subprocess
import tempfile
import time
from contextlib import closing, suppress
from pathlib import Path

from run_tracing import CDP, get_json, loaded_modules


def check_dlls(browser, executable, system_bin):
    processes = browser.call("SystemInfo.getProcessInfo")["processInfo"]
    gpu = next(p for p in processes if p["type"] == "GPU")
    modules = loaded_modules(gpu["id"])
    for name in ("vk_swiftshader.dll", "vulkan-1.dll"):
        loaded = modules.get(name)
        expected = executable.parents[2] / "bin" / name
        if not loaded or Path(loaded).resolve() != expected.resolve(strict=True):
            raise ValueError(f"GPU loaded {loaded}, expected {expected}")
        print(f"GPU loaded {loaded}")
    renderer = next(p for p in processes if p["type"] == "renderer")
    modules = loaded_modules(renderer["id"])
    codec = next((path for name, path in modules.items()
                  if re.fullmatch(r"libaom(-[0-9]+)?\.dll", name)), None)
    if not codec or not Path(codec).parent.samefile(system_bin):
        raise ValueError(f"Renderer loaded {codec}, expected libaom in {system_bin}")
    print(f"Renderer loaded {codec}")


def exercise(executable, system_bin, profile):
    command = [
        str(executable), "--headless", "--no-sandbox", "--no-first-run",
        "--no-default-browser-check", "--disable-background-networking",
        "--user-data-dir=" + profile, "--remote-debugging-port=0",
        "--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader",
        "about:blank",
    ]
    env = os.environ.copy()
    for key in ("VK_DRIVER_FILES", "VK_ICD_FILENAMES"):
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
        print(browser.call("Browser.getVersion")["product"])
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
            if report["av1"] != 1 or not report["webgl"] or not report["webgl2"]:
                raise ValueError(report)
            print(json.dumps(report))
            if os.name == "nt":
                check_dlls(browser, executable, system_bin)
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
    args = parser.parse_args()
    executable = args.executable.resolve(strict=True)
    system_bin = args.system_bin or executable.parents[2] / "bin"
    with tempfile.TemporaryDirectory(prefix="chromium-test-") as profile:
        exercise(executable, system_bin, profile)
    print("PASS WebGL 1, WebGL 2 and AV1")


if __name__ == "__main__":
    main()
