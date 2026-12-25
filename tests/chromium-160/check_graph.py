"""Audit Ninja's actual inputs and resolved GN settings for each c160 consumer."""

import argparse
import json
import re
import subprocess
from pathlib import Path, PurePosixPath

TARGETS = {"chromium": "chrome", "electron": "electron", "qt": "QtWebEngineCore"}
LINKS = {
    "chrome": "chrome/chrome_dll.ninja",
    "chrome_renderer": "chrome/chrome_renderer.ninja",
    "electron": "electron/electron_app.ninja",
    "QtWebEngineCore": "qtcore/QtWebEngineCore.ninja",
    "qt_url_probe": "qt_url_probe/qt_url_probe.ninja",
}
REQUIRED = {
    "libbase-c160.dll.a",
    "libipc-c160.dll.a",
    "libmojo_core_embedder-c160.dll.a",
    "libthird_party_protobuf_protobuf_full_and_lite_library-c160.dll.a",
    "libv8-c160.dll.a",
    "libv8_libbase-c160.dll.a",
    "libv8_libperfetto-c160.dll.a",
    "libv8_libplatform-c160.dll.a",
}
TOOLS = {"protoc", "cppgen_plugin", "protozero_plugin", "protozero_descriptor_diff"}
CHROME_FILES = {
    "chrome.exe",
    "chrome_proxy.exe",
    "chrome_pwa_launcher.exe",
    "chrome.dll",
    "chrome_elf.dll",
    "chrome_renderer.dll",
    "chrome_wer.dll",
}
ELECTRON_FILES = {"electron.exe", "electron_wer.dll"}
MEDIA_LIBS = {
    "-laom",
    "-ldav1d",
    "-lavcodec",
    "-lavformat",
    "-lavutil",
    "-lFLAC",
    "-lopus",
    "-llcms2",
}
# These are common to all four application links. The URL-only probe
# and optional encoder libraries such as brotlienc have smaller scopes.
SYSTEM_LIBS = {
    "-lbrotlidec", "-lcrc32c", "-ldouble-conversion", "-lexpat", "-lflatbuffers",
    "-lfreetype", "-lharfbuzz", "-lhwy", "-licudt", "-licuin", "-licuuc", "-ljpeg",
    "-ljsoncpp", "-lminizip", "-lopenh264", "-lopenjp2", "-lre2", "-lsnappy",
    "-lSPIRV-Tools", "-ltiff", "-lvpx", "-lwebm", "-lwebp", "-lwoff2dec",
    "-lxml2", "-lxslt", "-lyuv", "-lz", "-lzip", "-lzstd",
}

# Chromium still needs shim headers, its XML and ZIP adapters and a source
# file that instantiates the header-only MSYS2 Vulkan Memory Allocator.
BUNDLED = re.compile(
    r"\bthird_party/(?:"
    r"brotli|crc32c|dav1d|double_conversion|expat|ffmpeg|flac|flatbuffers|"
    r"freetype|harfbuzz|highway|icu|jsoncpp|libaom|libjpeg|libjpeg_turbo|"
    r"libpng|libvpx|libwebm|libwebp|libxml|libxslt|libyuv|libzip|openh264|opus|"
    r"re2|snappy|spirv-tools|swiftshader|vulkan-loader|woff2|zlib|zstd|"
    r"pdfium/third_party/(?:fx_libopenjpeg|fx_tiff|libopenjpeg|libtiff)"
    r")/[^\s'\"]+\.(?:a|o|c|cc|cpp|cxx|asm|s|S)(?=[\s'\"]|$)"
)
XML_ADAPTER = re.compile(
    r"third_party/libxml/(?:chromium/|lib)?(libxml_utils|xml_reader|xml_writer)"
    r"(?:\.cc|/\1\.o|\.a)"
)


def check_pdfium(out):
    """The public ICC header must select the same library as its implementation."""
    for name in ("fxcodec/fxcodec", "fpdfapi/page/page"):
        rule = out / f"obj/third_party/pdfium/core/{name}.ninja"
        defines = next(
            (
                line.split()[2:]
                for line in rule.read_text(encoding="utf-8").splitlines()
                if line.startswith("defines =")
            ),
            [],
        )
        if "-DUSE_SYSTEM_LCMS2" not in defines:
            raise ValueError(f"{rule} lacks USE_SYSTEM_LCMS2")


def reject_bundled(text):
    text = text.replace("\\", "/")
    if "third_party/pdfium/third_party/fx_lcms2/" in text or (
        "third_party/pdfium/third_party/lcms/src/" in text
    ):
        raise ValueError("bundled PDFium Little CMS input")
    for match in BUNDLED.finditer(text):
        path = match[0]
        if path.startswith("third_party/zlib/google/") or XML_ADAPTER.fullmatch(path):
            continue
        raise ValueError(f"bundled system library input {path}")


def check_dawn(out):
    """Dawn's optional WinUI surfaces pull Windows SDK headers into Surface.h."""
    rule = out / "obj/third_party/dawn/src/dawn/native/sources.ninja"
    for line in rule.read_text(encoding="utf-8").splitlines():
        if line.startswith("defines ="):
            defines = {flag.removeprefix("-D").partition("=")[0] for flag in line.split()[2:]}
            if "DAWN_USE_WINDOWS_UI" in defines:
                raise ValueError(f"{rule} enables DAWN_USE_WINDOWS_UI on MinGW")
            if "DAWN_ENABLE_VULKAN_VALIDATION_LAYERS" in defines:
                raise ValueError(f"{rule} builds the unshipped Vulkan validation layers")
            for backend in ("DAWN_ENABLE_BACKEND_OPENGL", "DAWN_ENABLE_BACKEND_VULKAN"):
                if backend not in defines:
                    raise ValueError(f"{rule} lacks {backend}")
            return
    raise ValueError(f"No Dawn defines in {rule}")


def check_blink_flags(out):
    """GCC treats MSVC warning switches on the generated CSS rule as files."""
    rule = out / "obj/third_party/blink/renderer/core/core_generated_cc_only.ninja"
    for line in rule.read_text(encoding="utf-8").splitlines():
        if line.startswith(("cflags =", "cflags_cc =")):
            for flag in line.split()[2:]:
                if re.fullmatch(r"/wd\d+", flag.strip('"'), re.IGNORECASE):
                    raise ValueError(f"{rule} passes MSVC warning switch {flag} to MinGW")


def check_angle(out, target):
    """ANGLE uses the directory of the module containing its static code."""
    vk = out / "obj/third_party/angle/src/common/vulkan"
    prefix = ".." if target == "QtWebEngineCore" else r"..\.."
    for rule, define, path in (
        ("angle_libvulkan_loader", "ANGLE_MINGW_VULKAN_LOADER", r"bin\vulkan-1.dll"),
        (
            "angle_vulkan_icd",
            "ANGLE_VK_SWIFTSHADER_ICD_JSON",
            r"share\vulkan\icd.d\vk_swiftshader_icd.json",
        ),
    ):
        flags = (vk / (rule + ".ninja")).read_text().splitlines()[0]
        # GN quotes the C string for cmd.exe or the host's POSIX shell.
        values = re.findall(rf'-D{define}=\\"([^"]+)\\"', flags)
        expected = prefix + "\\" + path
        if values not in ([expected.replace("\\", "\\" * n)] for n in (2, 4)):
            raise ValueError(f"{target} expects {define} at {expected}, got {values}")


def check_content_client(rule, common_rule):
    """MinGW links the browser and renderer archives with --whole-archive."""
    archive = "obj/chrome/common/libcommon_lib.a"
    client = "obj/chrome/common/common_lib/chrome_content_client.o"
    links = re.findall(r"^build .*?: solink (.*)$", rule, re.MULTILINE)
    members = re.findall(
        rf"^build {re.escape(archive)}: alink (.*)$", common_rule, re.MULTILINE
    )
    if len(links) != 1 or len(members) != 1:
        raise ValueError("Missing or ambiguous ChromeContentClient link rules")
    # Implicit and order-only dependencies do not supply symbols to ld.
    inputs = links[0].partition(" |")[0].split()
    objects = members[0].partition(" |")[0].split()
    if inputs.count(archive) != 1 or objects.count(client) != 1:
        raise ValueError("Expected one ChromeContentClient from common_lib")
    if any(path.endswith("/chrome_content_client.o") for path in inputs):
        raise ValueError("Duplicate ChromeContentClient outside common_lib")


def check_runtime(target, rule):
    # Inspect the launcher itself. Data dependencies such as chrome_renderer
    # never appear as imports of chrome.dll.
    edges = [s for s in rule.splitlines() if s.startswith(f"build ./{target}.exe ")]
    if len(edges) != 1:
        raise ValueError(f"Expected one link edge for {target}.exe")
    files = set(re.findall(r" \./([^/ ]+\.(?:dll|exe))(?:\.TOC)?(?= |$)", edges[0]))
    if target == "electron":
        if "phony/electron/electron_wer" in edges[0].split():
            files.add("electron_wer.dll")
        expected = ELECTRON_FILES
    else:
        expected = CHROME_FILES
    if files != expected:
        raise ValueError(
            f"Review staged {target} runtime files {sorted(files ^ expected)}"
        )


def check_resources(target, paths):
    """Keep package staging in sync with the files Ninja actually produces."""
    required = {
        "chrome_100_percent.pak",
        "chrome_200_percent.pak",
        "resources.pak",
        "locales/en-US.pak",
    }
    if target == "chrome":
        required.update(
            {
                "160.0.8195.45.manifest",
                "IwaKeyDistribution/manifest.json",
                "IwaKeyDistribution/iwa-key-distribution.pb",
                "MEIPreload/manifest.json",
                "MEIPreload/preloaded_data.pb",
            }
        )
    elif target == "electron":
        required.add("resources/default_app.asar")
    else:
        raise ValueError(f"Unknown browser target {target}")
    if missing := required - paths:
        raise ValueError(f"{target} missing runtime data {sorted(missing)}")


def check_sdk_targets(out, paths, libraries):
    """Check that the application does not recompile targets supplied by the SDK."""
    # Match sdk.py's write_gni and the one exception in consumer.gn.
    # Chromium needs its own Rust bridge because base doesn't export cxx.cc.
    shared = set(libraries)
    for lib in libraries.values():
        shared.update(lib["contains"])
    shared.discard("//build/rust:cxx_cppdeps_lib")
    object_dirs = set()
    archives = {}
    for label in shared:
        directory, name = label.removeprefix("//").split(":")
        object_dirs.add(f"obj/{directory}/{name}")
        archives[f"obj/{directory}/lib{name}.a"] = f"obj/{directory}/{name}.ninja"
    for path in paths:
        if path.endswith(".o") and path.rpartition("/")[0] in object_dirs:
            raise ValueError(f"private copy of shared SDK object {path}")

    # GN keeps the static library edge for dependencies on the import lib.
    # It must have no explicit inputs, even before an archive has been built.
    for archive in paths & archives.keys():
        rule = out / archives[archive]
        prefix = f"build {archive}: "
        edges = [
            line.removeprefix(prefix).partition(" |")[0]
            for line in rule.read_text(encoding="utf-8").splitlines()
            if line.startswith(prefix)
        ]
        if edges != ["alink"]:
            raise ValueError(f"expected an empty SDK archive rule for {archive}")
        file = out / archive
        if file.exists():
            with file.open("rb") as stream:
                if stream.read(9) != b"!<arch>\n":
                    raise ValueError(f"expected an empty SDK archive {archive}")


def check_qt_chromium_sources(paths):
    # The Qt template used to compile these a second time. Qt links the
    # full Chromium archives, so duplicate definitions cannot be discarded.
    for group, names in (
        ("chrome/common/url_constants", ("webui_url_constants",)),
        (
            "components/security_interstitials/core/core",
            ("pref_names", "ssl_error_options_mask"),
        ),
        ("ui/webui/webui", ("mojo_web_ui_controller", "webui_util")),
    ):
        for name in names:
            if (
                f"obj/{group}/{name}.o" not in paths
                or f"obj/qtcore/qtwebengine_sources/{name}.o" in paths
            ):
                raise ValueError(f"expected only the Chromium object for {name}")
    # The extensions target compiles this file as a member of a jumbo unit.
    if "obj/qtcore/qtwebengine_sources/zipfile_installer.o" in paths or not any(
        p.endswith("/extensions/browser/zipfile_installer.cc") for p in paths
    ):
        raise ValueError("expected only the Chromium copy of zipfile_installer")
    # Both schemas declare chrome.mojom.WebRtcLoggingClient. Their generated
    # C++ files have different paths, so a source path comparison misses them.
    for group, name in (
        ("mojo_bindings", "webrtc_logging.mojom.o"),
        ("mojo_bindings_shared_cpp_sources", "webrtc_logging.mojom-shared.o"),
    ):
        expected = f"obj/chrome/common/{group}/{name}"
        if {path for path in paths if path.endswith(f"/{name}")} != {expected}:
            raise ValueError(f"expected only the Chromium object for {name}")


def check_qt_extensions(paths):
    for owner in ("chrome", "qtwebengine"):
        registry = f"obj/{owner}/browser/extensions/api/api_registration/generated_api_registration.o"
        if registry not in paths:
            raise ValueError(f"missing {owner} extension registry")
    # Chrome's full extension registry also pulls its desktop AI,
    # search and theme implementations into the Qt DLL.
    for path in paths:
        if re.match(r"obj/chrome/browser/(actor|ai|glic|search|themes)/.*\.o$", path):
            raise ValueError(f"unexpected Chrome desktop object {path}")
        if re.match(
            r"obj/chrome/common/extensions/api/generated_api_types/"
            r"(tabs|resources_private|webrtc_desktop_capture_private)\.o$",
            path,
        ):
            raise ValueError(f"duplicate Qt extension schema {path}")


def check_inputs(inputs, out=None, prefix=None, *, target=None):
    reject_bundled(inputs)
    paths = {
        line.strip().strip("'\"").replace("\\", "/") for line in inputs.splitlines()
    }
    if target in {"chrome", "electron"}:
        check_resources(target, paths)
    if target == "QtWebEngineCore":
        check_qt_chromium_sources(paths)
        check_qt_extensions(paths)
    missing = REQUIRED - {PurePosixPath(path).name for path in paths}
    if missing:
        raise ValueError(f"missing shared libraries {sorted(missing)}")
    if prefix is not None:
        supplied = {
            (out / path).resolve()
            for path in paths
            if PurePosixPath(path).stem in TOOLS and path.endswith(".exe")
        }
        directory = prefix / "share/chromium-base-c160"
        manifest = json.loads((directory / "manifest.json").read_text())
        check_sdk_targets(out, paths, manifest["libraries"])
        for name in sorted(TOOLS):
            tool = directory / "bin" / f"{name}.exe"
            if (
                manifest.get("tools", {}).get(name) != f"bin/{name}.exe"
                or not tool.is_file()
                or not tool.stat().st_size
                or tool.resolve() not in supplied
            ):
                raise ValueError(f"missing shared generator {tool}")
            staged = out / tool.name
            if not staged.is_file() or staged.read_bytes() != tool.read_bytes():
                raise ValueError(f"generator differs from installed SDK {staged}")
    for path in sorted(paths):
        if re.search(
            r"(?:^|/)third_party/protobuf/(?:libprotobuf_(?:full|lite)_library\.a$|"
            r"(?:protobuf_(?:full|lite)_library|protoc)/.*\.o$)",
            path,
        ):
            raise ValueError(f"private Protobuf input {path}")
        if re.search(
            r"(?:^|/)(?:v8/(?:src/|include/(?!js_protocol))|third_party/electron_node/deps/v8/(?!tools/))",
            path,
        ):
            raise ValueError(f"private engine input {path}")
        if re.search(
            r"(?:^|/)libv8_monolith\.a$|(?:^|/)lib[\w.+-]+-c(?!160\.)\d+\.dll(?:\.a)?$",
            path,
        ):
            raise ValueError(f"wrong engine generation or linkage {path}")
        if re.search(
            r"(?:^|/)(?:vk_swiftshader\.dll|vk_swiftshader_icd\.json|vulkan-1\.dll)$",
            path,
        ):
            raise ValueError(f"private Vulkan payload {path}")


def installed_libraries(prefix):
    share = prefix / "share"
    v8 = json.loads((share / "v8-c160/build-manifest.json").read_text())
    base = json.loads((share / "chromium-base-c160/manifest.json").read_text())
    if (
        base["slot"] != "c160"
        or v8["slot"] != "c160"
        or base["chromium_version"] != "160.0.8195.45"
        or base["chromium_version"] != v8["chromium_version"]
        or base["vendor_sha256"] != v8["vendor_archive_sha256"]
    ):
        raise ValueError("SDKs have different Chromium sources")
    imports = {
        prefix / path for name, path in v8["libraries"].items() if name.startswith("v8")
    }
    imports.update(
        prefix / "lib/chromium-c160" / item["implib"]
        for item in base["libraries"].values()
    )
    for path in imports:
        if (
            not path.resolve().is_relative_to(prefix.resolve())
            or not path.is_file()
            or not path.stat().st_size
        ):
            raise ValueError(f"missing installed import {path}")
    return {path.resolve() for path in imports}


def check_qt_objects(rule):
    # Check the final DLL edge. A transitive build dependency alone does
    # not supply definitions for the profile adapter or the GCM driver.
    edges = re.findall(r"^build .*?: solink (.*)$", rule, re.MULTILINE)
    if len(edges) != 1:
        raise ValueError("expected one QtWebEngineCore link edge")
    objects = edges[0].split(" |", 1)[0].split()
    for path in (
        "qtwebengine_spellcheck_sources/spell_check_host_chrome_impl",
        "qtwebengine_spellcheck_sources/spelling_request",
        "qtwebengine_sources/window_capture_win",
        "devtools_sources/visual_logging",
    ):
        if objects.count(f"obj/qtcore/{path}.o") != 1:
            raise ValueError(f"expected exactly one Qt object for {path}")
    groups = {
        "chrome/browser/profiles/profile": (
            "profile",
            "profile_selections",
            "profile_keyed_service_factory",
        ),
        "chrome/common/extensions/extensions": (
            "chrome_api_permissions",
            "chrome_permission_message_provider",
            "chrome_permission_message_rules",
        ),
        "components/os_crypt/async/browser/dpapi_key_provider": ("dpapi_key_provider",),
    }
    for group, names in groups.items():
        for name in names:
            expected = f"obj/{group}/{name}.o"
            if (
                objects.count(expected) != 1
                or f"obj/qtcore/qtwebengine_sources/{name}.o" in objects
            ):
                raise ValueError(f"expected exactly one Chromium object for {name}")


def link_libraries(rule):
    lines = re.findall(r"^  libs = (.*)$", rule, re.MULTILINE)
    if len(lines) != 1:
        raise ValueError("expected one final link command")
    return [
        token.replace("$:", ":").replace("$ ", " ")
        for token in re.split(r"(?<!\$) +", lines[0])
        if token
    ]


def check_link(rule, installed=None, *, application=True):
    # A host tool can bring in an import library without the application
    # linking it. Inspect the final link edge separately from the input tree.
    reject_bundled(rule)
    flags = link_libraries(rule)
    libraries = {
        Path(token).name for token in flags if re.search(r"-c\d+\.dll\.a$", token)
    }
    check_inputs("\n".join(libraries))
    if "-lv8_monolith" in flags or any(t.endswith("libv8_monolith.a") for t in flags):
        raise ValueError("static V8 in final link")
    if application and (missing := MEDIA_LIBS.difference(flags)):
        raise ValueError(
            f"missing system media libraries in final link {sorted(missing)}"
        )
    if application and (missing := SYSTEM_LIBS.difference(flags)):
        raise ValueError(f"missing system libraries in final link {sorted(missing)}")
    if installed is not None:
        linked = {
            Path(token).resolve()
            for token in flags
            if re.search(r"-c\d+\.dll\.a$", token)
        }
        if linked != installed:
            raise ValueError(
                f"wrong SDK import paths {sorted(map(str, linked ^ installed))[:8]}"
            )
    return libraries


def check_flags(sdk, expected):
    for name in ("flags", "public_defines", "private_defines", "disabled_defines"):
        lhs, rhs = sdk[name], expected[name]
        if name == "flags":
            if lhs != rhs:
                delta = sorted(
                    k for k in lhs.keys() | rhs.keys() if lhs.get(k) != rhs.get(k)
                )
                raise ValueError(f"consumer V8 flags differ {delta}")
        else:
            delta = set(lhs) ^ set(rhs)
            if name == "private_defines":
                delta.discard("V8_TLS_USED_IN_LIBRARY")
            if delta:
                raise ValueError(f"consumer {name} differ {sorted(delta)}")
    if expected["flags"]["v8_embedder_data_array_size"] != 40:
        raise ValueError("Node requires embedder slot 39")
    if expected["flags"]["v8_embedder_string"] != "-electron.27ffcd7390799f67":
        raise ValueError("unexpected Electron patch fingerprint")
    if expected["runtime"] != "ucrt64":
        raise ValueError("unexpected Windows runtime")
    if (
        expected["version"] != "16.0.141.27"
        or expected["revision"] != "0270a46d728e10b4a1c09f079da0fcf6b4bd2ff8"
    ):
        raise ValueError("unexpected Chromium 160 V8 revision")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--v8-config", type=Path, required=True, help="producer v8-sdk-config.json"
    )
    for name in TARGETS:
        parser.add_argument(
            "--" + name, type=Path, required=True, help="GN output directory"
        )
    parser.add_argument("--qt-probe", type=Path, help="also validate the Qt URL test")
    parser.add_argument(
        "--prefix",
        type=Path,
        help="verify all paths against both installed SDK manifests",
    )
    args = parser.parse_args()
    sdk = json.loads(args.v8_config.read_text())
    installed = installed_libraries(args.prefix) if args.prefix else None
    targets = dict(TARGETS)
    if args.qt_probe:
        targets["qt_probe"] = "qt_url_probe"
    baseline = None
    for name, target in targets.items():
        out = getattr(args, name)
        expected = json.loads((out / "gen/v8/system-v8-expected.json").read_text())
        check_flags(sdk, expected)
        inputs = subprocess.check_output(
            ["ninja", "-C", str(out), "-t", "inputs", target], text=True
        )
        check_inputs(inputs, out, args.prefix, target=target)
        rule = (out / "obj" / LINKS[target]).read_text(encoding="utf-8")
        linked = check_link(rule, installed, application=target != "qt_url_probe")
        if target != "qt_url_probe":
            check_blink_flags(out)
            check_dawn(out)
            check_pdfium(out)
            check_angle(out, target)
        if target == "chrome":
            launcher = out / "obj/chrome/chrome_initial.ninja"
            check_runtime(target, launcher.read_text(encoding="utf-8"))
            common = (out / "obj/chrome/common/common_lib.ninja").read_text(
                encoding="utf-8"
            )
            renderer = (out / "obj" / LINKS["chrome_renderer"]).read_text(
                encoding="utf-8"
            )
            check_content_client(rule, common)
            check_content_client(renderer, common)
            if check_link(renderer, installed) != linked:
                raise ValueError("chrome_renderer.dll uses a different shared SDK")
        elif target == "electron":
            check_runtime(target, rule)
        elif target == "QtWebEngineCore":
            check_qt_objects(rule)
        if baseline is None:
            baseline = linked
        elif target != "qt_url_probe" and linked != baseline:
            raise ValueError(
                f"{target} shared import set differs {sorted(linked ^ baseline)}"
            )
        print(
            f"PASS {target} shares V8, base, IPC and Mojo ({len(sdk['flags'])} flags, "
            f"{len(linked)} c160 imports)"
        )


if __name__ == "__main__":
    main()
