"""Generate Qt's own Mojo, extension, resource and moc files in a GN graph."""

import argparse
import os
import shlex
import subprocess
from pathlib import Path

FEATURE_TABLES = {"qtcore/qt_api_features.h", "qtcore/qt_permission_features.h"}
EXTENSION_HEADERS = FEATURE_TABLES | {"chrome/grit/renderer_resources_resources.h"}

REQUIRED = {
    *(f"gen/{path}" for path in EXTENSION_HEADERS),
    "gen/chrome/renderer_resources_resources.pak",
    "gen/qtwebengine/qt_webengine_resources.pak",
    "gen/qtwebengine/browser/extensions/resources/extensions_ui_qt_resources.pak",
    "gen/qtwebengine/browser/qtwebchannel.mojom.h",
    "gen/qtwebengine/browser/qtwebenginepage.mojom.h",
    "gen/qtwebengine/common/renderer_configuration.mojom.h",
    "gen/qtwebengine/common/plugin.mojom.h",
    "gen/chrome/common/media/webrtc_logging.mojom.h",
    "gen/qtwebengine/userscript/userscript.mojom.h",
    "gen/qtwebengine/browser/extensions/webui/extensions_ui_qt.mojom.h",
    "gen/qtwebengine/common/extensions/api/generated_schemas.h",
    "gen/qtcore/.moc/moc_resource_request_body_qt.cpp",
    "gen/services/network/public/mojom/qt_cookie_filter.mojom.h",
}

VULKAN_HEADERS = ("gen/gpu/vulkan/buildflags.h", "gen/ui/gl/buildflags.h")


def check_vulkan(out):
    """The Qt device uses both Chromium's format helpers and Win32 handles."""
    for path in VULKAN_HEADERS:
        if (
            "#define BUILDFLAG_INTERNAL_ENABLE_VULKAN() (1)"
            not in (out / path).read_text().splitlines()
        ):
            raise ValueError(f"Vulkan disabled in {path}")
    rule = (out / "obj/qtcore/QtWebEngineCore.ninja").read_text()
    defines = next(line for line in rule.splitlines() if line.startswith("defines = "))
    if "-DVK_USE_PLATFORM_WIN32_KHR" not in defines.split():
        raise ValueError("QtWebEngineCore lacks Vulkan Win32 declarations")
    if "native_skia_output_device_vulkan.o:" not in rule:
        raise ValueError("QtWebEngineCore lacks its Vulkan compositor")


# CMake compiles the public API sources separately. Generate the same headers
# that a full Chromium build would provide before compiling those objects.
API_INTERFACES = (
    "components/content_settings/core/common/content_settings",
    "components/content_settings/core/common/content_settings_types",
    "components/content_settings/core/common/content_settings_enums",
    "components/payments/mojom/payment_request_data",
    "mojo/public/interfaces/bindings/native_struct",
    "mojo/public/mojom/base/time",
    "sandbox/policy/mojom/context",
    "services/network/public/mojom/cookie_manager",
    "services/network/public/mojom/cookie_partition_key",
    "services/network/public/mojom/qt_cookie_filter",
    "services/network/public/mojom/schemeful_site",
    "third_party/blink/public/mojom/credentialmanagement/credential_manager",
    "third_party/blink/public/mojom/webauthn/authenticator",
    "url/mojom/origin",
    "url/mojom/scheme_host_port",
    "url/mojom/url",
)


def check_clipboard(inputs):
    # Both the upstream Qt implementation and ClipboardWin define
    # ui::Clipboard::Create(). Use Chromium's Win32 implementation.
    by_name = {Path(path.replace("\\", "/")).name for path in inputs.splitlines()}
    if "clipboard_win.cc" not in by_name:
        raise ValueError("Missing Chromium Win32 clipboard")
    conflicts = by_name & {
        "clipboard_qt.cpp",
        "clipboard_util_win.cpp",
        "moc_clipboard_change_observer.cpp",
    }
    if conflicts:
        raise ValueError(f"Duplicate Qt clipboard sources {sorted(conflicts)}")


def generated(inputs):
    targets = {line.strip().replace("\\", "/") for line in inputs.splitlines()}
    duplicate = "gen/qtwebengine/common/media/webrtc_logging.mojom"
    if any(t.startswith(duplicate) for t in targets):
        raise ValueError("Duplicate Qt WebRTC logging bindings")
    missing = REQUIRED - targets
    if missing:
        raise ValueError(f"Missing Qt targets {sorted(missing)}")
    # Chrome's renderer header and resource pack sit outside the Qt trees.
    # Request every required output even on a clean build directory.
    return sorted(
        REQUIRED
        | {
            t
            for t in targets
            if (
                t.startswith(("gen/qtcore/", "gen/qtwebengine/"))
                and t.endswith((".cc", ".cpp", ".h", ".moc", ".pak"))
            )
            or (
                t.startswith(
                    (
                        "gen/base/",
                        "gen/build/",
                        "gen/content/public/",
                        "gen/crypto/",
                        "gen/media/",
                        "gen/net/",
                        "gen/printing/",
                        "gen/services/network/",
                        "gen/components/spellcheck/",
                        "gen/url/",
                    )
                )
                and t.endswith("buildflags.h")
            )
        }
        | {
            f"gen/{name}.mojom{suffix}.h"
            for name in API_INTERFACES
            for suffix in ("", "-shared", "-features", "-forward")
        }
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    ninja = ["ninja", "-C", str(args.out)]
    inputs = subprocess.check_output(
        [*ninja, "-t", "inputs", "QtWebEngineCore"], text=True
    )
    check_clipboard(inputs)
    targets = sorted(set(generated(inputs)).union(VULKAN_HEADERS))
    flags = shlex.split(os.environ.get("NINJAFLAGS", "-j2"))
    # Stay under Windows' command line length when names grow.
    for offset in range(0, len(targets), 100):
        subprocess.run([*ninja, *flags, *targets[offset : offset + 100]], check=True)
    for name in targets:
        if not (args.out / name).is_file():
            raise ValueError(f"Build did not generate {name}")
    for name in REQUIRED:
        if not (args.out / name).stat().st_size:
            raise ValueError(f"Empty Qt output {name}")
    check_vulkan(args.out)
    print(f"PASS {len(targets)} generated Qt and Chromium files")


if __name__ == "__main__":
    main()
