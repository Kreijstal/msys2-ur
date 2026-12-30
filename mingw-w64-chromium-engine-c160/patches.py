"""Apply Electron's Windows source queues and the engine changes after the common MinGW port.

Also write application.patch: the same changes without the rest of Electron, for
applications that only use the engine.
"""

import json
import os
import re
import shutil
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent

# The SDK has to build these first, including the SequenceCheckerImpl layout.
SHARED = {
    "boringssl_build_gn.patch",
    "build_add_electron_tracing_category.patch",
    "chore_introduce_blocking_api_for_electron.patch",
    "chore_register_node_as_a_dynamic_trace_category_prefix.patch",
    "build_add_public_config_simdutf_config.patch",
    "fix_use_fresh_lazynow_for_onendworkitemimpl_after_didruntask.patch",
    "cherry-pick-c94539306e3e.patch",
}
# The V8 producer owns its full queue. BoringSSL is part of the shared base.
# FFmpeg is the system DLL. Squirrel.Mac is a macOS-only updater.
# Applications have their own chrome/ and GN root file.
PRIVATE = ("chrome/", "electron/", "third_party/electron_node/", "third_party/nan/", ".gn")
# The few Electron files that the patched engine sources and GN files name.
SUPPORT = (
    "electron/LICENSE",
    "electron/build/config/BUILD.gn",
    "electron/script/generate-mas-config.py",
    "electron/shell/renderer/electron_smooth_round_rect.cc",
    "electron/shell/renderer/electron_smooth_round_rect.h",
)
PORT = HERE / "port"
touched = set()
SKIP = {"v8", "boringssl", "ffmpeg", "squirrel.mac"}


def apply():
    shutil.rmtree(PORT, ignore_errors=True)
    pins = Path("electron/DEPS").read_text()
    for key, version in (
        ("chromium_version", "160.0.8195.45"),
        ("node_version", "v26.15.0"),
        ("nan_version", "a1b4ba8f4bf2f46d2f270dbbb7bc0af482dc3e32"),
    ):
        if not re.search(rf"'{key}':\s*'{re.escape(version)}'", pins):
            raise ValueError(f"unexpected Electron {key}")
    count = 0
    shared = set()
    for item in json.loads(Path("electron/patches/config.json").read_text()):
        queue = Path(item["patch_dir"]).relative_to("src")
        if queue.name in SKIP:
            continue
        cwd = Path(item["repo"]).relative_to("src")
        for name in (queue / ".patches").read_text().splitlines():
            if not name:
                continue
            args = ["git", "apply", "--whitespace=nowarn"]
            if queue.name == "chromium":
                if name in SHARED:
                    shared.add(name)
                    continue
                # These files are absent from Chromium's lite release.
                args.append("--exclude=third_party/blink/web_tests/*")
                if name == "adjust_accessibility_ui_for_electron.patch":
                    # Preserve MinGW's native accessibility guard.
                    patch("0001-electron-accessibility.patch")
                    count += 1
                    continue
                if name == "build_make_libcxx_abi_unstable_false_for_electron.patch":
                    # MinGW already moves both ValueCounter methods out of line.
                    args += ["--exclude=extensions/common/value_counter.*"]
                if (
                    name
                    == "revert_only_preload_swiftshader_in_gpu_sandbox_init_when_allowed.patch"
                ):
                    # ANGLE uses the system ICD. Do not preload a bundled DLL.
                    continue
            elif queue.name == "node":
                # Node's release archive omits these files.
                args += ["--exclude=deps/uv/docs/*", "--exclude=deps/uv/test/*"]
            keep(queue / name, cwd)
            subprocess.run([*args, (queue / name).resolve()], cwd=cwd, check=True)
            count += 1
    if shared != SHARED:
        raise ValueError(f"Electron changed its common patch list: {SHARED - shared}")
    patch("0002-electron-node-mingw.patch")
    patch("0003-electron-rolldown.patch")
    patch("0004-node-probe.patch")
    # Follow the branding guard in Electron's AutoPipSettingsHelper patch.
    patch("0005-picture-in-picture.patch")
    patch("engine.patch")
    application_patch()
    print(f"Applied {count} Electron patches and the MinGW port")


def keep(name, cwd=Path(".")):
    """Save the files of a patch as they were before the first change."""
    for line in Path(name).read_text(encoding="utf-8", errors="replace").splitlines():
        match = re.match(r"(?:---|\+\+\+) [ab]/([^\t]+)|rename (?:from|to) (.+)", line)
        if not match:
            continue
        path = (cwd / (match[1] or match[2])).as_posix()
        if path in touched or path.startswith(PRIVATE):
            continue
        touched.add(path)
        if Path(path).is_file():
            (PORT / path).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, PORT / path)


def application_patch():
    text = b""
    for path in sorted(touched.union(SUPPORT)):
        old, new = PORT / path, Path(path)
        if not old.is_file() and not new.is_file():
            continue
        run = subprocess.run(
            ["git", "diff", "--no-index", "--no-renames", "--",
             old if old.is_file() else "/dev/null", new if new.is_file() else "/dev/null"],
            capture_output=True, env={**os.environ, "MSYS2_ARG_CONV_EXCL": "*"}, check=False)
        if run.returncode > 1:
            raise ValueError(run.stderr.decode())
        if not run.stdout:
            continue
        body = run.stdout[run.stdout.index(b"@@ ") :]
        name = path.encode()
        text += b"--- " + (b"a/" + name if old.is_file() else b"/dev/null") + b"\n"
        text += b"+++ " + (b"b/" + name if new.is_file() else b"/dev/null") + b"\n" + body
    (HERE / "application.patch").write_bytes(text)


def patch(name):
    keep(HERE / name)
    subprocess.run(
        ["patch", "--binary", "--batch", "-s", "-F0", "-Np1", "-i", HERE / name],
        check=True,
    )


if __name__ == "__main__":
    apply()
