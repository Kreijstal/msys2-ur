"""Apply Electron's Windows source queues after the common MinGW port."""

import json
import re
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
SKIP = {"v8", "boringssl", "ffmpeg", "squirrel.mac"}


def apply():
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
            subprocess.run([*args, (queue / name).resolve()], cwd=cwd, check=True)
            count += 1
    if shared != SHARED:
        raise ValueError(f"Electron changed its common patch list: {SHARED - shared}")
    patch("0002-electron-node-mingw.patch")
    patch("0003-electron-rolldown.patch")
    patch("0004-node-probe.patch")
    # Follow the branding guard in Electron's AutoPipSettingsHelper patch.
    patch("0005-picture-in-picture.patch")
    print(f"Applied {count} Electron patches and the MinGW port")


def patch(name):
    subprocess.run(
        ["patch", "--binary", "--batch", "-s", "-F0", "-Np1", "-i", HERE / name],
        check=True,
    )


if __name__ == "__main__":
    apply()
