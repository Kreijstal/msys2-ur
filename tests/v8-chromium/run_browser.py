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

from check_modules import check_processes, check_version
from run_tracing import CDP, get_json, loaded_modules

MARK = "ucrt64-media-page"


def trace_page(page):
    # SystemInfo includes spare renderers. Mark the page that ran probe()
    # while its DevTools session is still attached.
    page.call("Tracing.start", {
        "categories": "-*,blink.user_timing", "transferMode": "ReportEvents",
    })
    try:
        result = page.call("Runtime.evaluate", {"expression": f"performance.mark('{MARK}')"})
        if "exceptionDetails" in result:
            raise ValueError(result["exceptionDetails"])
    finally:
        page.call("Tracing.end")
    if page.wait("Tracing.tracingComplete").get("dataLossOccurred"):
        raise ValueError("Incomplete renderer trace")


def page_pid(events, processes):
    pids = {
        entry["pid"]
        for event in events if event["method"] == "Tracing.dataCollected"
        for entry in event["params"]["value"]
        if entry.get("name") == MARK and entry.get("cat") == "blink.user_timing"
    }
    renderers = {p["id"] for p in processes if p["type"] == "renderer"}
    if len(pids) != 1 or not pids.issubset(renderers):
        raise ValueError(f"Page marker {pids} did not identify one live renderer in {renderers}")
    return pids.pop()


def check_renderer(modules, directory, separate):
    expected = "chrome_renderer.dll" if separate else "chrome.dll"
    engines = {"chrome.dll", "chrome_renderer.dll"} & modules.keys()
    if engines != {expected} or not Path(modules[expected]).samefile(directory / expected):
        raise ValueError(f"Expected {directory / expected}, renderer loaded "
                         f"{[modules[name] for name in engines]}")
    print(f"PASS renderer loaded {modules[expected]}")


def check_dlls(processes, executable, system_bin, slot, renderer_pid, separate):
    gpu_pid = next(p["id"] for p in processes if p["type"] == "GPU")
    if slot:
        roles = {
            "browser": next(p["id"] for p in processes if p["type"] == "browser"),
            "renderer": renderer_pid,
            "GPU": gpu_pid,
        }
        snapshots = check_processes(roles, system_bin, slot)
        if slot == "c160":
            check_renderer(snapshots["renderer"], executable.parent, separate)
        gpu_modules, renderer_modules = snapshots["GPU"], snapshots["renderer"]
    else:
        gpu_modules = loaded_modules(gpu_pid)
        renderer_modules = loaded_modules(renderer_pid)
    for name in ("vk_swiftshader.dll", "vulkan-1.dll"):
        loaded = gpu_modules.get(name)
        expected = executable.parents[2] / "bin" / name
        if not loaded or Path(loaded).resolve() != expected.resolve(strict=True):
            raise ValueError(f"GPU loaded {loaded}, expected {expected}")
        print(f"GPU loaded {loaded}")
    if slot == "c160":
        return  # check_processes already checked all seven media DLLs.
    codec = next((path for name, path in renderer_modules.items()
                  if re.fullmatch(r"libaom(-[0-9]+)?\.dll", name)), None)
    if not codec or not Path(codec).parent.samefile(system_bin):
        raise ValueError(f"Renderer loaded {codec}, expected libaom in {system_bin}")
    print(f"Renderer loaded {codec}")


def exercise(executable, system_bin, profile, slot, separate):
    command = [
        str(executable), "--headless", "--no-first-run",
        "--no-default-browser-check", "--disable-background-networking",
        "--user-data-dir=" + profile, "--remote-debugging-port=0",
        "--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader",
        "about:blank",
    ]
    if separate is not None:
        mode = "enable" if separate else "disable"
        command.insert(-1, f"--{mode}-features=SeparateRendererBinary")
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
        if slot:
            if not version.startswith("Chrome/"):
                raise ValueError(f"Unexpected product {version}")
            check_version(slot, version.removeprefix("Chrome/"))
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
            trace_page(page)
            processes = browser.call("SystemInfo.getProcessInfo")["processInfo"]
            renderer_pid = page_pid(page.events, processes)
            print(f"Media page renderer PID {renderer_pid}")
            if os.name == "nt":
                check_dlls(processes, executable, system_bin, slot, renderer_pid, separate)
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


def run(executable, system_bin, slot):
    for separate in ((True, False) if slot == "c160" else (None,)):
        with tempfile.TemporaryDirectory(prefix="chromium-test-") as profile:
            exercise(executable, system_bin, profile, slot, separate)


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
    run(executable, system_bin, args.slot)
    print("PASS WebGL 1, WebGL 2 and AV1 encode/decode")


if __name__ == "__main__":
    main()
