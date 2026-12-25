"""Small checks that run without downloading or building an engine."""

import copy
import hashlib
import importlib.util
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import check_electron
import check_graph
import check_media
import check_objects
import check_webui
import compare_sources

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
V8 = REPO / "mingw-w64-v8-c160"
BASE = REPO / "mingw-w64-chromium-base-c160"
QT = REPO / "tests/qt6-webengine/chromium-160"
VERSION = "160.0.8195.45"
REVISION = "0270a46d728e10b4a1c09f079da0fcf6b4bd2ff8"
ARCHIVE = "5dcc1a13bd6516c1b6ffe3d7f564608becab215816cb22b8a5288fee1c103524"


def load_module(file):
    spec = importlib.util.spec_from_file_location(file.stem, file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def recipe(directory):
    fields = subprocess.check_output(
        [
            "bash",
            "-ec",
            """
            MINGW_PACKAGE_PREFIX=mingw-w64-ucrt-x86_64
            MINGW_PREFIX=/ucrt64
            source ./PKGBUILD
            test "${#source[@]}" = "${#sha256sums[@]}"
            for i in "${!source[@]}"; do
                printf '%s %s\n' "${sha256sums[$i]}" "${source[$i]}"
            done
            printf 'dep %s\n' "${depends[@]}"
            printf 'build %s\n' "${makedepends[@]}"
        """,
        ],
        cwd=directory,
        text=True,
    )
    return [line.split(" ", 1) for line in fields.splitlines()]


class SharedSources(unittest.TestCase):
    def test_base_input_manifest(self):
        sdk = load_module(BASE / "sdk.py")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            out, source = root / "out", root / "src"
            out.mkdir()
            source.mkdir()
            deps = (
                "obj/test.o: #deps 5, deps mtime 123 (VALID)\n"
                "    ../src/base/test.cc\n    gen/base/flags.h\n"
                "    ../src/base/test.cc\n    ../src/base/../base/test.cc\n"
                "    ../other/unused.h\n"
            )
            with patch.object(
                sdk.subprocess, "run", return_value=SimpleNamespace(stdout=deps)
            ):
                self.assertEqual(
                    sdk.compiled_inputs(out, source),
                    {"source": {"base/test.cc"}, "gen": {"base/flags.h"}},
                )

    def test_base_runtime_dependencies(self):
        deps = {path for kind, path in recipe(BASE) if kind == "dep"}
        for package in (
            "cc-libs",
            "double-conversion",
            "icu",
            "re2",
            "snappy",
            "zlib",
            "zstd",
        ):
            self.assertIn(f"mingw-w64-ucrt-x86_64-{package}", deps)

    def test_recipes_use_one_archive_and_pinned_local_inputs(self):
        for directory in (BASE, V8, HERE / "chromium", HERE / "electron", QT):
            with self.subTest(directory=directory):
                sources = recipe(directory)
                self.assertEqual(
                    sources[0],
                    [
                        ARCHIVE,
                        f"https://commondatastorage.googleapis.com/chromium-browser-official/chromium-{VERSION}-lite.tar.xz",
                    ],
                )
                for digest, path in sources:
                    if digest not in {"dep", "build"} and "://" not in path:
                        self.assertEqual(
                            hashlib.sha256((directory / path).read_bytes()).hexdigest(),
                            digest,
                            path,
                        )
                deps = [path for kind, path in sources if kind == "dep"]
                if directory != V8:
                    self.assertIn("mingw-w64-ucrt-x86_64-v8-c160=16.0.141.27", deps)
                if directory.parent == HERE or directory == QT:
                    # Version the build dependency for changes to the common
                    # source patches, even when the SDK ABI is unchanged.
                    self.assertIn(
                        f"mingw-w64-ucrt-x86_64-chromium-base-c160>={VERSION}-20",
                        [path for kind, path in sources if kind == "build"],
                    )
                    self.assertIn(
                        f"mingw-w64-ucrt-x86_64-chromium-base-c160={VERSION}", deps
                    )
                    self.assertIn(
                        "mingw-w64-ucrt-x86_64-chromium-sandbox-access-c160", deps
                    )
                    self.assertIn(
                        'source "${_integration}/prepare.sh"',
                        (directory / "PKGBUILD").read_text(),
                    )

    def test_qt_only_downloads_its_own_chromium_additions(self):
        sources = [path for kind, path in recipe(QT) if kind not in {"dep", "build"}]
        additions = [p for p in sources if "qt/qtwebengine-chromium/" in p]
        self.assertEqual(sum("/commit/" in p for p in additions), 2)
        self.assertEqual(sum("/chromium/" in p for p in additions), 49)
        self.assertEqual(len({p.split("::")[0] for p in additions}), len(additions))
        self.assertFalse(any("webrtc_logging.mojom" in p for p in additions))
        for path in additions:
            self.assertRegex(
                path,
                r"/(commit/[a-f0-9]{40}\.patch|chromium/qtwebengine/.+|"
                r"chromium/chrome/browser/profiles/profile\.(?:cc|h)|"
                r"chromium/extensions/common/api/_webengine_api_features\.json)$",
            )
        self.assertFalse(any("thirdparty" in path for path in sources))

    def test_shared_profiles(self):
        self.assertIn(
            "v8_embedder_data_array_size=40", (V8 / "abi-profile.gn").read_text()
        )
        self.assertNotIn("v8_monolith", (V8 / "PKGBUILD").read_text())
        render = [
            "bash",
            "-ec",
            'source "$1"; chromium_args "$2" /ucrt64 "$3"',
            "--",
            BASE / "prepare.sh",
        ]
        for product in ("chromium", "electron", "qtwebengine"):
            flags = subprocess.check_output(
                [*render, product, HERE / "electron/args.gn"], text=True
            )
            self.assertIn("use_system_v8=true", flags)
            self.assertNotRegex(flags, r'jumbo_build_excluded\s*=.*"//base:base"')
            self.assertIn("v8_embedder_data_array_size=40", flags)
            self.assertIn('v8_embedder_string="-electron.27ffcd7390799f67"', flags)
            self.assertIn("/share/chromium-base-c160/sdk.gni", flags)
            self.assertEqual(
                'import("//electron/build/args/all.gn")' in flags, product == "electron"
            )
            self.assertEqual("is_qtwebengine=true" in flags, product == "qtwebengine")

    def test_identity(self):
        gate = load_module(BASE / "gate.py")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "chrome").mkdir()
            (root / "chrome/VERSION").write_text(
                "MAJOR=160\nMINOR=0\nBUILD=8195\nPATCH=45\n"
            )
            manifest = {
                "chromium_version": VERSION,
                "vendor_sha256": ARCHIVE,
                "slot": "c160",
                "sources": {"foo": "1"},
                "generated": {"bar": "2"},
            }
            gate.check_identity(manifest, root)
            for key, value in (
                ("slot", "c159"),
                ("chromium_version", "160.0.8195.46"),
                ("vendor_sha256", "SKIP"),
                ("sources", {}),
                ("generated", {}),
            ):
                with self.subTest(key=key), self.assertRaises(ValueError):
                    gate.check_identity({**manifest, key: value}, root)


class ApplicationStaging(unittest.TestCase):
    def test_sandbox_hooks(self):
        products = {
            HERE / "chromium": "lib/chromium/*",
            HERE / "electron": "lib/electron/*",
            QT: "bin/QtWebEngineProcess.exe",
        }
        with tempfile.TemporaryDirectory() as tmp:
            for recipe_dir, trigger in products.items():
                with self.subTest(recipe=recipe_dir):
                    product = "qt6-webengine" if recipe_dir == QT else recipe_dir.name
                    subprocess.run(
                        [
                            "bash",
                            "-ec",
                            """
                            MINGW_PREFIX=/ucrt64
                            MINGW_PACKAGE_PREFIX=mingw-w64-ucrt-x86_64
                            source ./PKGBUILD
                            pkgdir=$1
                            source "$2"
                            chromium_sandbox_hook "$_realname"
                            """,
                            "--",
                            tmp,
                            str(BASE / "prepare.sh"),
                        ],
                        cwd=recipe_dir,
                        check=True,
                    )
                    hook = (
                        Path(tmp)
                        / "usr/share/libalpm/hooks"
                        / (f"mingw-w64-ucrt-x86_64-{product}-sandbox-c160.hook")
                    )
                    lines = hook.read_text().splitlines()
                    self.assertIn("When = PostTransaction", lines)
                    self.assertIn("Operation = Upgrade", lines)
                    self.assertIn("Operation = Install", lines)
                    self.assertIn("Target = ucrt64/bin/*.dll", lines)
                    self.assertIn(f"Target = ucrt64/{trigger}", lines)
                    self.assertIn(
                        f"Exec = /ucrt64/share/chromium-base-c160/bin/sandbox-access.exe {product}",
                        lines,
                    )

    def stage(self, root, product, dest, *, success=True):
        helper = "_stage_browser" if product == "chromium" else "_stage_electron"
        result = subprocess.run(
            [
                "bash",
                "-ec",
                """
                MINGW_PACKAGE_PREFIX=mingw-w64-ucrt-x86_64
                MINGW_PREFIX=/ucrt64
                source ./PKGBUILD
                srcdir=$1
                "$2" "$3"
                """,
                "--",
                str(root),
                helper,
                str(dest),
            ],
            cwd=HERE / product,
            check=False,
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 0 if success else 1, result.stderr)

    def test_isolated_staging(self):
        shared = {
            "chrome_100_percent.pak",
            "chrome_200_percent.pak",
            "resources.pak",
            "locales/en-US.pak",
            "locales/pt-BR.pak",
            "locales/pt-BR_FEMININE.pak",
        }
        electron = check_graph.ELECTRON_FILES | {"resources/default_app.asar"}
        browser = check_graph.CHROME_FILES | {
            f"{VERSION}.manifest",
            "MEIPreload/manifest.json",
            "MEIPreload/preloaded_data.pb",
            "IwaKeyDistribution/manifest.json",
            "IwaKeyDistribution/iwa-key-distribution.pb",
        }
        angle = {"libEGL.dll", "libGLESv2.dll"}
        external = {
            "base-c160.dll",
            "libv8-c160.dll",
            "vk_swiftshader.dll",
            "vulkan-1.dll",
            "locales/en-US.pak.info",
            "locales/stray.debug",
            "resources/inspector_overlay/inspector_overlay_resources.grd",
            "resources/inspector_overlay/main.js",
            "resources/old-c159.dll",
            "MEIPreload/stale.pb",
            "IwaKeyDistribution/stale.json",
        }
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            out = root / "out"
            for name in shared | electron | browser | angle | external:
                file = out / name
                file.parent.mkdir(parents=True, exist_ok=True)
                file.touch()
            flags = out / "gen/ui/gl/buildflags.h"
            flags.parent.mkdir(parents=True)
            for product, static, files in (
                ("chromium", 0, browser | angle),
                ("chromium", 1, browser),
                ("electron", 0, electron | angle | {"version"}),
                ("electron", 1, electron | {"version"}),
            ):
                with self.subTest(product=product, static=static):
                    dest = root / f"{product}-{static}"
                    flags.write_text(
                        f"#define BUILDFLAG_INTERNAL_USE_STATIC_ANGLE() ({static})\n"
                    )
                    self.stage(root, product, dest)
                    installed = {
                        f.relative_to(dest).as_posix()
                        for f in dest.rglob("*")
                        if f.is_file()
                    }
                    self.assertEqual(installed, files | shared)
            for product, subdir in (("electron", "resources"), ("chromium", "locales")):
                with self.subTest(product=product, private_dll=True):
                    dest = root / product
                    (dest / subdir).mkdir(parents=True)
                    (dest / subdir / "private-C160.DLL").touch()
                    self.stage(root, product, dest, success=False)
            for product, name in (
                ("electron", "resources/default_app.asar"),
                ("chromium", f"{VERSION}.manifest"),
                ("chromium", "IwaKeyDistribution/iwa-key-distribution.pb"),
                ("chromium", "MEIPreload/preloaded_data.pb"),
                ("chromium", "locales/en-US.pak"),
                ("electron", "locales/en-US.pak"),
            ):
                with self.subTest(product=product, missing=name):
                    (out / name).unlink()
                    try:
                        dest = root / "incomplete" / product / name
                        self.stage(root, product, dest, success=False)
                    finally:
                        (out / name).touch()


class ElectronBuild(unittest.TestCase):
    def test_frontend_object_inputs(self):
        names = [
            "obj/electron/chromium_src/chrome/accessibility_ui.o",
            "obj/electron/electron_lib/accessibility_ui.o",
        ]
        inputs = "\n".join(names + [
            "obj/electron/electron_app/electron.rc.o", "obj/chrome/main.o", "gen/test.cc"
        ])
        self.assertEqual(check_electron.frontend_objects(inputs), names)
        for bad in ("", inputs + "\n" + names[0], "obj/electron/../../bad.o"):
            with self.assertRaises(ValueError):
                check_electron.frontend_objects(bad)

    def test_frontend_linker_names(self):
        symbols = (
            "0000 T _ZN8electron3FooC1Ev\n"
            "     U _ZN8electron3FooC1Ev\n"
            "     U _ZN8electron3FooC2Ev\n"
        )
        self.assertEqual(check_electron.external_symbols(symbols), ["_ZN8electron3FooC2Ev"])

    def test_exact_v8_imports(self):
        names = ["__imp__ZN2v81aEv", "_ZN2v81bEv", "_ZN4node1cEv"]
        symbols = ["v8::a()", "v8::b()", "node::c()"]
        with patch("builtins.print"):
            check_electron.check_v8_references(names, symbols, set(names[:2]))
        for missing in names[:2]:
            provided = set(names) - {missing}
            provided.add(missing.removeprefix("__imp_") if missing == names[0] else "__imp_" + missing)
            with self.subTest(missing=missing), self.assertRaisesRegex(ValueError, "SDK"):
                check_electron.check_v8_references(names, symbols, provided)
        with self.assertRaisesRegex(ValueError, "No direct V8"):
            check_electron.check_v8_references(names[1:], symbols[1:], set(names))

    def test_frontend_internal_references(self):
        names = (
            "electron::ElectronBrowserClient::ElectronBrowserClient()",
            "electron::ElectronRendererClient::ElectronRendererClient()",
            "electron::api::BrowserWindow::BrowserWindow(gin::Arguments*)",
            "electron::SerializedValue::SerializedValue()",
            "electron::mojom::ElectronApiIPCProxy::Invoke(bool)",
            "node::mojom::NodeServiceProxy::Initialize()",
            "ImpressionEvent::ImpressionEvent()",
            "IsWindowSharingBlockedByDataProtection(content::DesktopMediaID const&)",
            "SpellingRequest::CombineResults()",
            "printing::PrintJob::StartPrinting()",
        )
        symbols = "".join(f"0000 T {name}\n" for name in names)
        with patch.object(check_electron, "check_electron_startup") as startup:
            check_electron.check_frontend(symbols, ["content::ContentMain()"])
            startup.assert_called_once_with(symbols)
            for name in names:
                with self.subTest(name=name), self.assertRaisesRegex(ValueError, "Missing"):
                    check_electron.check_frontend(symbols.replace(name, ""), [])
            for prefix in ("electron", "gin_helper", "asar", "node::mojom"):
                with self.subTest(prefix=prefix), self.assertRaisesRegex(ValueError, "Unresolved"):
                    check_electron.check_frontend(symbols, [f"{prefix}::Missing()"])

    def test_webnn_native_dispatch(self):
        graph = " U LiteRtAcceleratorImpl\n U dawn::native::GetProcs()\n"
        # A partial link can include the implementation even if nobody calls it.
        with self.assertRaisesRegex(ValueError, "GetProcs"):
            check_objects.check_webnn_graph(" U LiteRtAcceleratorImpl\n")
        with self.assertRaisesRegex(ValueError, "LiteRtAcceleratorImpl"):
            check_objects.check_webnn_graph(" U dawn::native::GetProcs()\n")
        with self.assertRaisesRegex(ValueError, "GetProcs"):
            check_objects.check_webnn_graph(graph.replace("GetProcs", "GetProcsAutogen"))
        check_objects.check_webnn_graph(graph)
        symbols = (
            " R LiteRtAcceleratorImpl\n T litert::ml_drift::CreateDelegate()\n"
            " T dawnProcSetProcs\n T wgpuCreateInstance\n"
            " T dawn::native::GetProcs()\n T dawn::native::GetProcsAutogen()\n"
            " T dawn::native::vulkan::Connect()\n T dawn::native::opengl::Connect()\n"
        )
        check_objects.check_webnn_link(symbols)
        for line in symbols.splitlines(keepends=True):
            with self.subTest(line=line), self.assertRaises(ValueError):
                check_objects.check_webnn_link(symbols.replace(line, ""))
        with self.assertRaisesRegex(ValueError, "dawnProcSetProcs"):
            check_objects.check_webnn_link(symbols + " U dawnProcSetProcs\n")

    def test_windows_startup_link(self):
        definitions = (
            "wWinMain",
            "electron::CheckCommandLineArguments(std::vector<int>)",
            "electron::ElectronCommandLine::Init(int, wchar_t const* const*)",
            "electron::fuses::IsRunAsNodeEnabled()",
            "electron::ElectronContentClient::ElectronContentClient()",
            "electron::ElectronMainDelegate::BasicStartupComplete()",
            "electron::ElectronBindings::BindProcess(v8::Isolate*)",
            "electron::JavascriptEnvironment::JavascriptEnvironment(uv_loop_s*)",
            "electron::NodeBindings::Create(uv_loop_s*)",
            "electron::NodeBindings::CreateEnvironment(v8::Isolate*)",
            "electron::NodeBindingsWin::PollEvents()",
            "electron::NodeMain()",
            "electron::NodeService::Initialize(node::mojom::NodeServiceParams)",
        )
        references = (
            "content::ContentMain(content::ContentMainParams)",
            "node::InitializeOncePerProcess(std::vector<std::string>)",
            "node::LoadEnvironment(node::Environment*)",
            "node::SpinEventLoop(node::Environment*)",
            "node::TearDownOncePerProcess()",
        )
        symbols = "".join(f"0000 T {name}\n" for name in definitions)
        symbols += "".join(f"     U {name}\n" for name in references)
        check_objects.check_electron_startup(symbols)
        for name in (*definitions, *references):
            with self.subTest(name=name), self.assertRaises(ValueError):
                check_objects.check_electron_startup(symbols.replace(name, ""))
        with self.assertRaisesRegex(ValueError, "wWinMain"):
            check_objects.check_electron_startup(symbols.replace("wWinMain", "wWinMainCRTStartup"))
        with self.assertRaisesRegex(ValueError, "Init"):
            check_objects.check_electron_startup(
                symbols + "     U electron::ElectronCommandLine::Init(int, char**)\n"
            )

    def test_single_implementation(self):
        paths = set(check_electron.REQUIRED)
        with self.assertRaisesRegex(ValueError, "Missing Blink"):
            check_electron.generated("\n".join(paths))
        paths.add("../../electron/shell/renderer/electron_smooth_round_rect.cc")
        self.assertEqual(
            set(check_electron.generated("\n".join(paths))), check_electron.REQUIRED
        )
        paths.add("obj/electron/electron_lib/electron_smooth_round_rect.o")
        with self.assertRaisesRegex(ValueError, "duplicates Blink"):
            check_electron.generated("\n".join(paths))

    def test_node_and_engine_agree(self):
        features = dict.fromkeys(
            (
                "v8_enable_pointer_compression",
                "v8_enable_pointer_compression_shared_cage",
                "v8_enable_sandbox",
                "v8_enable_javascript_promise_hooks",
            ),
            True,
        )
        variables = dict.fromkeys(features, 1)
        variables.update(
            clang=0,
            llvm_version=0,
            shlib_suffix="dll",
            node_module_version=154,
            node_use_node_snapshot="false",
            node_use_node_code_cache="false",
        )
        check_electron.check_config({"variables": variables}, features)
        for key in variables:
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, key):
                check_electron.check_config(
                    {"variables": {**variables, key: None}}, features
                )
        for key in features:
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, key):
                check_electron.check_config(
                    {"variables": variables}, {**features, key: False}
                )


class SourceComparison(unittest.TestCase):
    def test_windows_qt_capture(self):
        names = (
            "T QtWebEngineCore::DesktopMediaControllerPrivate::selectWindow(int)",
            "T QtWebEngineCore::MediaCaptureDevicesDispatcher::handleMediaAccessPermissionResponse(...)",
            "T QtWebEngineCore::MediaCaptureDevicesDispatcher::processDesktopCaptureAccessRequest(...)",
            "T NativeDesktopMediaList::Refresh(bool)",
            "T WebRtcTextLogHandler::StartLogging(...)",
            "T IsWindowSharingBlockedByDataProtection(content::DesktopMediaID const&)",
            "U __imp_GetWindowDisplayAffinity",
            "U kAudioServiceSandbox",
        )
        symbols = "".join(f" {name}\n" for name in names)
        check_objects.check_qt_capture(symbols)
        for name in names:
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, "Missing"):
                check_objects.check_qt_capture(symbols.replace(name, ""))
        for name in ("IsAudioServiceSandboxEnabled()", "g_browser_process"):
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, "desktop"):
                check_objects.check_qt_capture(symbols + f" U {name}\n")

    def test_windows_qt_spellcheck(self):
        names = (
            "SpellCheckHostChromeImpl::RequestTextCheck(",
            "SpellCheckHostChromeImpl::InitializeDictionaries(",
            "SpellcheckService::GetDictionaries(",
            "SpellingRequest::SpellingRequest(PlatformSpellChecker*",
            "SpellingRequest::CombineResults(",
            "SpellingRequest::~SpellingRequest(",
        )
        symbols = "".join(f" T {name})\n" for name in names)
        check_objects.check_qt_spellcheck(symbols)
        for name in names:
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, "definition"):
                check_objects.check_qt_spellcheck(symbols.replace(name, ""))
        with self.assertRaisesRegex(ValueError, "Unresolved"):
            check_objects.check_qt_spellcheck(symbols + " U SpellingRequest::Start()\n")

    def test_windows_qt_push_services(self):
        names = (
            "QtWebEngineCore::ProfileQt::GetPushMessagingService",
            "QtWebEngineCore::ProfileAdapter::setPushServiceEnabled",
            "QtWebEngineCore::PermissionManagerQt::ResetPermission",
            "QtWebEngineCore::PlatformNotificationServiceQt::ReadNextPersistentNotificationId",
            "PushMessagingServiceFactory::NotificationPermissionChanged",
            "PushMessagingServiceFactory::ResetForProfile",
            "PushMessagingServiceImpl::OnMessage",
            "PushMessagingServiceImpl::DeliverNextQueuedMessageForServiceWorkerRegistration",
            "PushMessagingServiceImpl::Shutdown",
            "PushMessagingNotificationManager::ProcessSilentPush",
            "gcm::GCMProfileServiceFactory::GetForProfile",
            "instance_id::InstanceIDProfileServiceFactory::GetForProfile",
            "os_crypt_async::DPAPIKeyProvider::GetKey",
            "os_crypt_async::OSCryptAsync::GetInstance",
            "os_crypt_async::InitWithExistingKey",
        )
        symbols = "".join(f" T {name}()\n" for name in names)
        check_objects.check_qt_push(symbols)
        for name in names:
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, "definition"):
                check_objects.check_qt_push(symbols.replace(f" T {name}(", f" U {name}("))
        for name in (
            "BudgetDatabase::SpendBudget(",
            "ForEachCurrentBrowserWindowInterfaceOrderedByActivation(",
            "PlatformNotificationServiceFactory::GetForProfile(",
            "HostContentSettingsMapFactory::GetForProfile(",
            "PermissionRevocationRequest::PermissionRevocationRequest(",
            "g_browser_process",
        ):
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, "desktop"):
                check_objects.check_qt_push(symbols + f" U {name}\n")

    def test_windows_qt_extension_providers(self):
        names = []
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for directory, owner in (
                ("chrome", "Chrome"),
                ("qtwebengine", "QtWebEngine"),
            ):
                handlers = check_objects.QT_HANDLERS[directory]
                self.assertEqual(len(handlers), 14 if directory == "chrome" else 3)
                path = (
                    root
                    / f"gen/{directory}/browser/extensions/api/generated_api_registration.cc"
                )
                path.parent.mkdir(parents=True)
                path.write_text(
                    "".join(f"&NewExtensionFunction<{name}>,\n" for name in handlers)
                )
                names.extend(
                    (
                        f"{owner}ExtensionsBrowserAPIProvider::RegisterExtensionFunctions(",
                        f"api::{owner}GeneratedFunctionRegistry::RegisterAll(",
                        f"api::{owner}GeneratedSchemas::Get(",
                        *(f"{name}::Run()" for name in handlers),
                    )
                )
            check_objects.check_qt_registries(root)
            original = path.read_text()
            for bad in (
                original.replace("TabsUpdateFunction", "WindowsCreateFunction"),
                original + "&NewExtensionFunction<TabsUpdateFunction>,\n",
                "",
            ):
                path.write_text(bad)
                with self.assertRaisesRegex(ValueError, "extension registry"):
                    check_objects.check_qt_registries(root)
        symbols = "".join(f"0000 T extensions::{name}\n" for name in names)
        check_objects.check_qt_extensions(symbols)
        for name in names:
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, "Missing"):
                check_objects.check_qt_extensions(symbols.replace(name, ""))
        for symbol in (
            "search::kIsNTPProcessKey",
            "extensions::ExtensionTabUtil::GetTabById(",
            "WebRtcLoggingController::UploadLog(",
        ):
            with self.subTest(symbol=symbol), self.assertRaisesRegex(ValueError, "Chrome desktop"):
                check_objects.check_qt_extensions(symbols + f" U {symbol}\n")

    def test_windows_qt_accessibility(self):
        definitions = (
            "content::AXInspectFactory::CreateBlinkFormatter()",
            "content::AXInspectFactory::CreatePlatformFormatter()",
            "content::AXInspectFactory::CreateFormatter(...)",
            "content::AXInspectFactory::CreateRecorder(...)",
            "content::AXInspectFactory::SupportedApis()",
            "content::AXInspectFactory::DefaultPlatformFormatterType()",
            "content::AXInspectFactory::DefaultPlatformRecorderType()",
            "ui::BrowserAccessibility::Create(...)",
            "ui::BrowserAccessibilityManager::Create(ui::AXTreeUpdate const&, ...)",
            "ui::BrowserAccessibilityManager::Create(ui::AXNodeIdDelegate&, ...)",
            "ui::BrowserAccessibilityManagerQt::BrowserAccessibilityManagerQt(...)",
            "QtWebEngineCore::BrowserAccessibilityQt::BrowserAccessibilityQt(...)",
            "AccessibilityUIMessageHandler::HandleRequestWebContentsTree(...)",
            "Profile::IsRegularProfile() const",
            "SpellcheckService::SpellcheckService(...)",
        )
        symbols = "".join(f"0000 T {name}\n" for name in definitions)
        check_objects.check_qt_accessibility(symbols)
        for name in definitions:
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, "Missing"):
                check_objects.check_qt_accessibility(symbols.replace(name, ""))
        for name in (
            "ForEachCurrentBrowserWindowInterfaceOrderedByActivation(...)",
            "WindowMetadataController::From(...)",
            "profiles::IsRegularUserProfile(...)",
        ):
            with self.subTest(name=name), self.assertRaisesRegex(
                ValueError, "Chrome desktop"
            ):
                check_objects.check_qt_accessibility(symbols + f"     U {name}\n")

    def test_windows_qt_devtools(self):
        definitions = (
            "QtWebEngineCore::DevToolsFrontendQt::Show(...)",
            "QtWebEngineCore::DevToolsFrontendQt::OpenInNewTab(...)",
            "QtWebEngineCore::WebUIControllerFactoryQt::CreateWebUIControllerForURL(...)",
            "DevToolsUI::GetTrustPolicy()",
            "DevToolsDataSource::StartDataRequest(...)",
            "DevToolsUIBindings::IsValidFrontendURL(...)",
            "DevToolsUIBindings::ReadyToCommitNavigation(...)",
            "DevToolsUIBindings::DispatchHttpRequest(...)",
            "DevToolsUIBindings::GetHostConfigDictionary(...)",
            "DevToolsUIBindings::SaveToFile(...)",
            "ImpressionEvent::ImpressionEvent()",
            "ImpressionEvent::~ImpressionEvent()",
            "DevToolsFileHelper::ConnectAutomaticFileSystem(...)",
            "DevToolsHttpServiceRegistry::Request(...)",
            "DevToolsHttpServiceRegistry::RequestAsStream(...)",
        )
        symbols = "".join(f"0000 T {name}\n" for name in definitions)
        check_objects.check_qt_devtools(symbols)
        for name in definitions:
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, "Missing"):
                check_objects.check_qt_devtools(symbols.replace(name, ""))
        for name in (
            "g_browser_process",
            "DevToolsSelectFileDialog::SelectFile(...)",
            "FileSystemAccessPermissionContextFactory::GetForProfile(...)",
            "ThemeServiceFactory::GetForProfile(...)",
            "AidaClient::CanUseAida(...)",
            "GlobalBrowserCollection::GetInstance()",
            "about_flags::GetCurrentFlagsState()",
            "chrome::ShowTabModal(...)",
        ):
            with self.subTest(name=name), self.assertRaisesRegex(
                ValueError, "Chrome desktop"
            ):
                check_objects.check_qt_devtools(symbols + f"     U {name}\n")

    def test_windows_qt_printing(self):
        definitions = (
            "QtWebEngineCore::PrintViewManagerBaseQt::CreateNewPrintJob(...)",
            "QtWebEngineCore::PrintViewManagerQt::PrintToPDFInternal(...)",
            "printing::PrintJob::Initialize(...)",
            "printing::PrintJobManager::OnStarted(printing::PrintJob*)",
            "printing::PrintJobWorker::SpoolDocument()",
            "printing::PrinterQuery::Create(...)",
            "printing::getApplicationLocale[abi:cxx11]()",
        )
        symbols = "".join(f"0000 T {name}\n" for name in definitions)
        check_objects.check_qt_printing(symbols)
        for name in definitions:
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, "Missing"):
                check_objects.check_qt_printing(symbols.replace(name, ""))
        for name in (
            "g_browser_process",
            "prefs::kPdfUseSkiaRendererEnabled",
            "printing::PrinterQueryOop::PrinterQueryOop(...)",
            "printing::ShouldPrintJobOop()",
            "printing::PdfConverter::StartPdfConverter(...)",
        ):
            with self.subTest(name=name), self.assertRaisesRegex(
                ValueError, "Chrome desktop"
            ):
                check_objects.check_qt_printing(symbols + f"     U {name}\n")

    def test_windows_qt_services(self):
        definitions = (
            "T ChromeSigninClient::ChromeSigninClient(Profile*)",
            "T IdentityManagerFactory::GetForProfile(Profile*)",
            "T ProfileMetricsServiceFactory::GetForProfile(Profile*)",
            "T WaitForNetworkCallbackHelperChrome::WaitForNetworkCallbackHelperChrome(bool)",
            "R browser_actuator::kBrowserActuatorOAuth2ScopeParam[abi:cxx11]",
            "R site_token_provider::features::kSiteTokenOAuth2Scope[abi:cxx11]",
            "T webrtc_event_logging::DoesProfileDefaultToLoggingEnabled(...)",
            "T webrtc_event_logging::WebRtcEventLogUploaderImpl::StartUpload(...)",
            "T WebRtcLogUploader::GetInstance()",
            "T WebRtcLoggingController::IsWebRtcTextLogAllowed(...)",
            "T WebRtcTextLogHandler::StartLogging(...)",
        )
        symbols = "".join(f"0000 {line}\n" for line in definitions)
        check_objects.check_qt_services(symbols)
        for line in definitions:
            with self.subTest(line=line), self.assertRaisesRegex(ValueError, "Missing"):
                check_objects.check_qt_services(symbols.replace(line, "U" + line[1:]))
        for dependency in (
            "g_browser_process",
            "CookieSettingsFactory::GetForProfile(Profile*)",
            "ProfileManager::GetProfileByPath(...)",
            "WebDataServiceFactory::GetTokenWebDataForProfile(...)",
        ):
            with self.subTest(dependency=dependency), self.assertRaisesRegex(
                ValueError, "Chrome desktop"
            ):
                check_objects.check_qt_services(symbols + f"     U {dependency}\n")
        providers = check_objects.QT_SERVICES
        self.assertNotEqual(
            providers["browser_actuator_features"], providers["site_token_features"]
        )

    def test_windows_qt_factories(self):
        qt = (
            "0000 T content::CreateWebContentsView(content::WebContentsImpl*)\n"
            "0100 T gpu::CreateVulkanImplementation(bool, bool, bool)\n"
            "     U QtWebEngineCore::WebContentsViewQt::WebContentsViewQt(content::WebContents*)\n"
            "     U gpu::VulkanImplementationQt::VulkanImplementationQt()\n"
            "     U gpu::VulkanImplementationWin32::VulkanImplementationWin32(bool)\n"
        )
        symbols = {
            "chromium_overrides": qt,
            "web_contents_view_aura": "     U content::CreateWebContentsView(...)\n",
            "font_list_win": "0000 T content::GetFontList_SlowBlocking()\n",
            "os_exchange_data_provider_factory": (
                "0000 T ui::OSExchangeDataProviderFactory::CreateProvider()\n"
            ),
            "vulkan_factory": "",
        }
        self.assertEqual(set(symbols), set(check_objects.QT_FACTORIES))
        check_objects.check_qt_factories(symbols)
        for change in (
            {"web_contents_view_aura": "0000 T content::CreateWebContentsView(...)"},
            {"chromium_overrides": qt + symbols["font_list_win"]},
            {"chromium_overrides": qt + symbols["os_exchange_data_provider_factory"]},
            {"chromium_overrides": qt.replace("bool, bool, bool", "bool, bool")},
            {"vulkan_factory": "0000 T gpu::CreateVulkanImplementation(bool, bool)"},
            {"chromium_overrides": qt.replace("Win32", "Other")},
            {"chromium_overrides": qt.replace("VulkanImplementationQt", "Other")},
            {"chromium_overrides": qt.replace("WebContentsViewQt", "Other")},
            {"font_list_win": ""},
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                check_objects.check_qt_factories(symbols | change)

    def test_discover_frontend(self):
        group = "electron/electron_lib"
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            rule = out / f"obj/{group}.ninja"
            rule.parent.mkdir(parents=True)
            rule.write_text(
                f"build obj/{group}/main.o: cxx ../src/main.cc || deps\n"
                f"build obj/{group}/fuses.o: cxx gen/electron/fuses.cc | inputs\n"
                f"build obj/{group}/helper.o: cc ../src/helper.c\n"
                "build obj/other/main.o: cxx ../other/main.cc\n"
            )
            self.assertEqual(
                check_objects.frontend_rules(out, "electron"),
                {name: f"obj/{group}/{name}.o" for name in ("main", "fuses")},
            )
            rule.write_text("build all: phony\n")
            with self.assertRaisesRegex(ValueError, "No C\\+\\+"):
                check_objects.frontend_rules(out, "electron")

    def test_prepare_generated_sources(self):
        entries = {
            "fuses": "g++ -DQT -c gen/electron/fuses.cc",
            "other": "g++ -DQT -c ../src/other.cc",
        }
        with (
            patch.object(check_objects, "generated_headers", return_value=set()),
            patch.object(check_objects.subprocess, "run") as run,
        ):
            run.return_value.stdout = ""
            check_objects.prepare(Path("out"), entries)
            first = run.call_args_list[0].args[0]
            self.assertEqual(first[:3], ["ninja", "-C", "out"])
            self.assertEqual(first[-1], "gen/electron/fuses.cc")
            self.assertEqual(len(run.call_args_list), 3)

    def test_jumbo_generated_members(self):
        merged = "gen/content/browser/browser_jumbo_1.cc"
        generated = "gen/content/browser/devtools/protocol/audits.cc"
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.object(check_objects, "generated_headers", return_value=set()),
            patch.object(check_objects.subprocess, "run") as run,
        ):
            out = Path(tmp)
            (out / merged).parent.mkdir(parents=True)
            (out / merged).write_text(
                f'#include "{generated}"\n#include "../chromium/content/browser/other.cc"\n'
            )
            run.return_value.stdout = ""
            check_objects.prepare(out, {"browser_jumbo_1": f"g++ -c {merged}"})
            calls = [call.args[0] for call in run.call_args_list]
            self.assertEqual(
                [cmd[-1] for cmd in calls if cmd[0] == "ninja"], [merged, generated]
            )

    def test_qt_makepkg_layout(self):
        relative = "url/url_util.cc"
        for root in (
            "../chromium-160.0.8195.45",
            "../../../../../../qtwebengine-" + "a" * 40 + "/src/3rdparty/chromium",
        ):
            matched = compare_sources.SOURCE.fullmatch(root + "/" + relative)
            self.assertEqual(matched[1], relative)

    def test_webui_cache_source_list(self):
        manifest = "gen/web/build_code_cache_manifest.json"
        command = (
            "  command = python ../tools/generate_code_cache.py --util_path generator "
            f"--out_folder gen/web/code_cache --out_manifest {manifest} "
            "--in_files web.js sub/other.js"
        )
        rule = (
            f"build {manifest} gen/web/code_cache/web.js.code_cache "
            "gen/web/code_cache/sub/other.js.code_cache: webui"
        )
        grd = (
            "  command = python ../tools/generate_grd.py --out-grd "
            f"gen/web/code_cache_resources.grd --manifest-files {manifest}"
        )
        manifests, descriptors = check_webui.read_graph([command, rule, grd])
        self.assertEqual(
            manifests[manifest]["files"],
            ["web.js.code_cache", "sub/other.js.code_cache"],
        )
        self.assertIn(Path("gen/web/code_cache_resources.grd"), descriptors)
        for lines in (
            [command],
            [rule],
            [command, rule, rule],
            [command, rule.replace("other.js", "different.js")],
            [command, rule, grd.replace("gen/web/", "gen/../")],
        ):
            with self.subTest(lines=lines), self.assertRaises(ValueError):
                check_webui.read_graph(lines)

    def test_isolated_compilation(self):
        target = "obj/electron/electron_lib/node_main.o"
        line = f"g++ -MD -MF {target}.d -DFLAG=1 -c ../src/node_main.cc -o {target}"
        with patch.object(check_objects.subprocess, "check_output", return_value=line):
            commands = check_objects.commands(Path("."), "electron", ["node_main"])
            self.assertEqual(
                commands, {"node_main": "g++ -DFLAG=1 -c ../src/node_main.cc"}
            )
            with self.assertRaisesRegex(ValueError, "Unknown"):
                check_objects.commands(Path("."), "chromium", ["node_main"])
        self.assertEqual(
            check_objects.missing(
                "test.o: a.h b.h gen/c.h dawn/dawn_version.h",
                {
                    "gen/b.h",
                    "gen/c.h",
                    "gen/third_party/dawn/include/dawn/dawn_version.h",
                },
                "g++ -Igen -Igen/third_party/dawn/include",
            ),
            {"gen/b.h", "gen/third_party/dawn/include/dawn/dawn_version.h"},
        )

    def test_compile_jumbo_member(self):
        merged = "gen/content/browser/browser_jumbo_1.cc"
        line = f"build {merged} other.cc: browser__jumbo_merge_rule | ../src/a.cc ../src/b.cc"
        command = f"g++ -DQT -c {merged}"
        self.assertEqual(
            check_objects.jumbo_command(command, [line], "a"), "g++ -DQT -c ../src/a.cc"
        )
        for bad in [line.replace("/a.cc", "/aa.cc"), line + " ../other/a.cc"]:
            with self.assertRaisesRegex(ValueError, "Missing or ambiguous"):
                check_objects.jumbo_command(command, [bad], "a")

    def test_compile_whole_jumbo(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            for group in check_objects.JUMBO_GROUPS:
                rule = out / f"obj/{group}.ninja"
                rule.parent.mkdir(parents=True, exist_ok=True)
                name = Path(group).name
                rule.write_text(
                    f"build obj/{group}/other.o: cxx ../src/other.cc\n"
                    f"build obj/{group}/{name}_jumbo_1.o: cxx gen/{group}_jumbo_1.cc | deps\n"
                )
            target = "obj/net/net/net_jumbo_1.o"
            command = "g++ -DNET -c gen/net/net_jumbo_1.cc"
            with patch.object(
                check_objects, "compile_rules", return_value={target: command}
            ) as compile_rules:
                result = check_objects.commands(out, "qt", ["net_jumbo_1"], jumbo=True)
                self.assertEqual(result, {"net_jumbo_1": command})
                self.assertEqual(list(compile_rules.call_args.args[1]), [target])
                with self.assertRaisesRegex(ValueError, "Unknown"):
                    check_objects.commands(out, "electron", ["other"], jumbo=True)
            rule = out / "obj/net/net.ninja"
            text = rule.read_text()
            mismatch = text.replace("_1.o", "_2.o").replace("_1.cc", "_3.cc")
            for invalid in (
                "",
                text.replace("_1.", "_2."),
                text + text,
                text + mismatch,
            ):
                rule.write_text(invalid)
                with self.assertRaisesRegex(ValueError, "net/net"):
                    check_objects.jumbo_rules(out)

    def test_jumbo_selection_follows_the_source(self):
        names = ["browser_jumbo_1", "browser_jumbo_2"]
        rules = {
            name: (
                f"obj/content/browser/browser/{name}.o",
                f"gen/content/browser/{name}.cc",
            )
            for name in names
        }
        sources = ["content/browser/a.cc", "content/browser/b.cc"]
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.object(check_objects, "jumbo_rules", return_value=rules),
            patch.object(check_objects, "generate") as generate,
            patch.object(check_objects, "compile_rules") as compile_rules,
        ):
            out = Path(tmp)
            (out / "gen/content/browser").mkdir(parents=True)
            for name, root in zip(
                names,
                (
                    f"../chromium-{VERSION}",
                    f"../../../../../qtwebengine-{'a' * 40}/src/3rdparty/chromium",
                ),
            ):
                for _, merged in rules.values():
                    (out / merged).write_text(
                        '#include "gen/content/browser/a.cc"\n'
                        f'#include "{root}/another/content/browser/a.cc"\n'
                    )
                obj, merged = rules[name]
                command = f"g++ -DQT -c {merged}"
                compile_rules.return_value = {obj: command}
                (out / merged).write_text(
                    "".join(f'#include "{root}/{path}"\n' for path in sources)
                )
                result = check_objects.commands(out, "qt", sources, jumbo=True)
                self.assertEqual(result, {name: command})
                self.assertEqual(list(compile_rules.call_args.args[1]), [obj])
                self.assertEqual(
                    set(generate.call_args.args[1]), {s for _, s in rules.values()}
                )
            with self.assertRaisesRegex(ValueError, "content/browser/missing.cc"):
                check_objects.commands(
                    out, "qt", ["content/browser/missing.cc"], jumbo=True
                )
            (out / rules[names[0]][1]).write_text(f'#include "{root}/{sources[0]}"\n')
            with self.assertRaisesRegex(ValueError, "content/browser/a.cc"):
                check_objects.commands(out, "qt", sources, jumbo=True)

    def test_jumbo_action(self):
        names = {"gen/net/net_jumbo_1.cc", "gen/net/net_jumbo_2.cc"}
        rule = (
            "build gen/net/net_jumbo_1.cc gen/net/net_jumbo_2.cc: net__jumbo_merge_rule "
            "| ../src/build/config/merge_for_jumbo.py ../src/a.cc ../src/b.cc"
        )
        self.assertEqual(
            compare_sources.expand_jumbo([rule], names | {"../src/c.cc"}),
            {"../src/a.cc", "../src/b.cc", "../src/c.cc"},
        )
        with self.assertRaisesRegex(ValueError, "Incomplete"):
            compare_sources.expand_jumbo([rule], {"gen/net/net_jumbo_1.cc"})
        with self.assertRaisesRegex(ValueError, "Unresolved"):
            compare_sources.expand_jumbo([], names)

    def test_local_changes_and_additions(self):
        report = compare_sources.compare(
            {
                "chromium": {"a.cc": "1", "b.cc": "2"},
                "electron": {"a.cc": "1", "b.cc": "3"},
                "qt": {"a.cc": "1", "b.cc": "2", "c.cc": "4"},
            }
        )
        self.assertEqual(report["identical"], 1)
        self.assertEqual(set(report["differences"]), {"b.cc", "c.cc"})
        self.assertIsNone(report["differences"]["c.cc"]["electron"])

    def test_native_source_inventory(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            out = root / "out/chromium"
            out.mkdir(parents=True)
            entry = "chrome/app/chrome_exe_main_win.cc"
            (root / "chrome/app").mkdir(parents=True)
            version = root / "chrome/VERSION"
            version.write_text("MAJOR=160\nMINOR=0\nBUILD=8195\nPATCH=45\n")
            sources = [entry, "a.cc", "b.c", "c.S", "d.asm", "e.rs", "f.cpp"]
            for name in sources:
                (root / name).write_bytes(name.encode())
            paths = ["../../" + s for s in ["chrome/VERSION", *sources]]
            paths += ["gen/a.cc", "obj/a.o", "../../third_party/unused.h"]
            result = compare_sources.inventory(out, "chromium", paths)
            self.assertEqual(set(result), set(sources))
            self.assertEqual(result["e.rs"], hashlib.sha256(b"e.rs").hexdigest())
            with self.assertRaisesRegex(ValueError, "missing"):
                compare_sources.inventory(out, "electron", paths)
            with self.assertRaisesRegex(ValueError, "one chrome/VERSION"):
                compare_sources.inventory(out, "chromium", paths + ["../other/chrome/VERSION"])
            with self.assertRaisesRegex(ValueError, "ambiguous"):
                compare_sources.inventory(out, "chromium", paths + ["../../../outside.cc"])
            version.write_text("MAJOR=159\n")
            with self.assertRaisesRegex(ValueError, "160.0.8195.45"):
                compare_sources.inventory(out, "chromium", paths)

    def test_full_source_fingerprint(self):
        inputs = {
            "chromium": {"a.cc": "1", "b.cc": "2", "c.rs": "3"},
            "electron": {"b.cc": "4", "a.cc": "1", "c.rs": "5"},
            "qt": {"a.cc": "1", "b.cc": "2", "d.c": "6"},
        }
        result = compare_sources.full_report(inputs)
        self.assertEqual((result["common"], result["identical"]), (2, 1))
        self.assertEqual(set(result["differences"]), {"b.cc", "c.rs"})
        expected = result["sha256"]
        inputs["chromium"] = dict(reversed(list(inputs["chromium"].items())))
        self.assertEqual(compare_sources.full_report(inputs)["sha256"], expected)
        for action in ("modify", "rename", "drop"):
            candidate = copy.deepcopy(inputs)
            qt = candidate["qt"]
            if action == "modify":
                qt["a.cc"] = "7"
            elif action == "rename":
                qt["e.c"] = qt.pop("d.c")
            else:
                del qt["d.c"]
            with self.subTest(action=action):
                self.assertNotEqual(compare_sources.full_report(candidate)["sha256"], expected)

    def test_inventory_mismatch_keeps_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            args = SimpleNamespace(
                chromium=path, electron=path, qt=path, report=path / "report.json",
                expect="0" * 64,
            )
            with (
                patch.object(compare_sources.subprocess, "check_output", return_value=""),
                patch.object(compare_sources, "inventory", return_value={"a.cc": "1"}),
                patch("builtins.print"),
            ):
                with self.assertRaisesRegex(SystemExit, "Source inputs changed"):
                    compare_sources.audit(args)
                report = json.loads(args.report.read_text())
                self.assertEqual(report["identical"], 1)
                args.expect = report["sha256"]
                compare_sources.audit(args)


class LinkGraph(unittest.TestCase):
    def test_chromium_dll_startup(self):
        body = (
            "0000 T DllMain\n"
            "0000 T ChromeMainDelegate::BasicStartupComplete()\n"
            "0000 T ChromeMainDelegate::CreateContentClient()\n"
            "0000 T ChromeContentClient::ChromeContentClient()\n"
            "0000 R ChromeContentClient::kPDFInternalPluginPath\n"
            "     U content::ContentMain(content::ContentMainParams)\n"
        )
        for entry in ("ChromeMain", "ChromeRendererMain"):
            symbols = f"0000 T {entry}\n" + body
            check_objects.check_chromium_startup(symbols, entry)
            for line in symbols.splitlines():
                with self.subTest(line=line), self.assertRaises(ValueError):
                    check_objects.check_chromium_startup(symbols.replace(line, ""), entry)
            for bad in (
                symbols.replace(entry + "\n", entry + "Stub\n"),
                symbols + "     U ChromeContentClient::AddPlugins()\n",
                symbols + "     U ChromeMainDelegate::CreateContentClient()\n",
            ):
                with self.assertRaises(ValueError):
                    check_objects.check_chromium_startup(bad, entry)

    def test_dawn_mingw_surfaces(self):
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory)
            rule = out / "obj/third_party/dawn/src/dawn/native/sources.ninja"
            rule.parent.mkdir(parents=True)
            flags = (
                "defines = -DDAWN_ENABLE_BACKEND_OPENGL -DDAWN_ENABLE_BACKEND_OPENGLES"
                " -DDAWN_ENABLE_BACKEND_VULKAN"
            )
            rule.write_text(flags + "\n")
            check_graph.check_dawn(out)
            for backend in ("OPENGL", "VULKAN"):
                with self.subTest(backend=backend):
                    define = "DAWN_ENABLE_BACKEND_" + backend
                    rule.write_text(flags.replace("-D" + define, "", 1) + "\n")
                    with self.assertRaisesRegex(ValueError, define):
                        check_graph.check_dawn(out)
            for bad in ("-DDAWN_USE_WINDOWS_UI", "-DDAWN_USE_WINDOWS_UI=1"):
                with self.subTest(flag=bad):
                    rule.write_text(f"{flags} {bad}\n")
                    with self.assertRaisesRegex(ValueError, "DAWN_USE_WINDOWS_UI"):
                        check_graph.check_dawn(out)
            rule.write_text(flags + " -DDAWN_ENABLE_VULKAN_VALIDATION_LAYERS\n")
            with self.assertRaisesRegex(ValueError, "validation layers"):
                check_graph.check_dawn(out)

    def test_blink_generated_css_flags(self):
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory)
            rule = out / "obj/third_party/blink/renderer/core/core_generated_cc_only.ninja"
            rule.parent.mkdir(parents=True)
            rule.write_text("cflags = -Wall\ncflags_cc = -Wno-switch\n")
            check_graph.check_blink_flags(out)
            for flags in ("cflags = -Wall /wd4065", 'cflags_cc = "/WD4065" -O2'):
                with self.subTest(flags=flags):
                    rule.write_text(flags)
                    with self.assertRaisesRegex(ValueError, "MSVC warning switch"):
                        check_graph.check_blink_flags(out)

    def test_application_resources(self):
        common = {
            "chrome_100_percent.pak",
            "chrome_200_percent.pak",
            "resources.pak",
            "locales/en-US.pak",
        }
        specific = {
            "chrome": {
                f"{VERSION}.manifest",
                "IwaKeyDistribution/manifest.json",
                "IwaKeyDistribution/iwa-key-distribution.pb",
                "MEIPreload/manifest.json",
                "MEIPreload/preloaded_data.pb",
            },
            "electron": {"resources/default_app.asar"},
        }
        for target, extra in specific.items():
            paths = common | extra
            check_graph.check_resources(target, paths)
            for name in paths:
                with (
                    self.subTest(target=target, missing=name),
                    self.assertRaisesRegex(ValueError, "missing runtime data"),
                ):
                    check_graph.check_resources(target, paths - {name})

    def test_module_relative_vulkan_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            vk = out / "obj/third_party/angle/src/common/vulkan"
            vk.mkdir(parents=True)
            for target in ("chrome", "electron", "QtWebEngineCore"):
                levels = 1 if target == "QtWebEngineCore" else 2
                for escapes in (2, 4):
                    sep = "\\" * escapes
                    for rule, name, suffix in (
                        (
                            "angle_libvulkan_loader",
                            "ANGLE_MINGW_VULKAN_LOADER",
                            "bin/vulkan-1.dll",
                        ),
                        (
                            "angle_vulkan_icd",
                            "ANGLE_VK_SWIFTSHADER_ICD_JSON",
                            "share/vulkan/icd.d/vk_swiftshader_icd.json",
                        ),
                    ):
                        path = sep.join([".."] * levels + suffix.split("/"))
                        (vk / (rule + ".ninja")).write_text(
                            rf"defines = -D{name}=\"{path}\""
                        )
                    check_graph.check_angle(out, target)
                    wrong = "chrome" if levels == 1 else "QtWebEngineCore"
                    with self.assertRaisesRegex(
                        ValueError, "ANGLE_MINGW_VULKAN_LOADER"
                    ):
                        check_graph.check_angle(out, wrong)
                    (vk / "angle_vulkan_icd.ninja").write_text("defines = ")
                    with self.assertRaisesRegex(
                        ValueError, "ANGLE_VK_SWIFTSHADER_ICD_JSON"
                    ):
                        check_graph.check_angle(out, target)

    def test_runtime_edge(self):
        helpers = " ".join(
            "./" + path + (".TOC" if path.endswith(".dll") else "")
            for path in sorted(check_graph.CHROME_FILES - {"chrome.exe"})
        )
        edge = "build ./chrome.exe ./exe.unstripped/chrome.exe: link a.o || " + helpers
        check_graph.check_runtime("chrome", edge)
        with self.assertRaisesRegex(ValueError, "chrome_extra.dll"):
            check_graph.check_runtime("chrome", edge + " ./chrome_extra.dll.TOC")
        edge = "build ./electron.exe ./exe.unstripped/electron.exe: link a.o"
        with self.assertRaisesRegex(ValueError, "electron_wer.dll"):
            check_graph.check_runtime("electron", edge)
        check_graph.check_runtime("electron", edge + " || phony/electron/electron_wer")

    def test_chrome_content_client_in_whole_archive(self):
        archive = "obj/chrome/common/libcommon_lib.a"
        common = "obj/chrome/common/common_lib/chrome_content_client.o"
        duplicate = "obj/chrome/chrome_renderer/chrome_content_client.o"
        bundle = f"build {archive}: alink {common} | generated.h\n"
        edge = f"build ./chrome_renderer.dll: solink main.o {archive} || data\n"
        check_graph.check_content_client(edge, bundle)
        for bad_edge, bad_bundle in (
            (edge.replace("main.o", duplicate), bundle),
            (edge.replace("main.o", archive), bundle),
            (edge.replace("main.o", "main.o |"), bundle),
            (edge, bundle.replace(common, "other.o || " + common)),
            (edge, bundle.replace(common, f"{common} {common}")),
        ):
            with (
                self.subTest(edge=bad_edge, bundle=bad_bundle),
                self.assertRaisesRegex(ValueError, "ChromeContentClient"),
            ):
                check_graph.check_content_client(bad_edge, bad_bundle)

    def test_installed_generators(self):
        self.assertEqual(set(load_module(BASE / "sdk.py").TOOLS), check_graph.TOOLS)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            directory = root / "share/chromium-base-c160"
            (directory / "bin").mkdir(parents=True)
            (root / "out").mkdir()
            tools = {name: f"bin/{name}.exe" for name in check_graph.TOOLS}
            for path in tools.values():
                (directory / path).write_bytes(b"test")
                (root / "out" / Path(path).name).write_bytes(b"test")
            manifest = {
                "tools": tools,
                "libraries": {"//base:base": {"contains": ["//base:base"]}},
            }
            (directory / "manifest.json").write_text(json.dumps(manifest))
            inputs = (
                "\n".join(check_graph.REQUIRED)
                + "\n"
                + "\n".join(
                    f"../share/chromium-base-c160/{path}" for path in tools.values()
                )
            )
            check_graph.check_inputs(inputs, root / "out", root)
            with self.assertRaisesRegex(ValueError, "obj/base/base/time.o"):
                check_graph.check_inputs(
                    inputs + "\nobj/base/base/time.o", root / "out", root
                )
            (root / "out/protoc.exe").write_bytes(b"unrelated")
            with self.assertRaisesRegex(ValueError, "generator differs"):
                check_graph.check_inputs(inputs, root / "out", root)
            (root / "out/protoc.exe").write_bytes(b"test")
            with self.assertRaisesRegex(ValueError, "missing shared generator"):
                check_graph.check_inputs(
                    inputs.replace("/bin/protoc.exe", "/other/protoc.exe"),
                    root / "out",
                    root,
                )
            (directory / tools["cppgen_plugin"]).unlink()
            with self.assertRaisesRegex(ValueError, "missing shared generator"):
                check_graph.check_inputs(inputs, root / "out", root)

    def test_shared_targets_have_no_private_objects(self):
        libraries = {
            "//base:base": {
                "contains": [
                    "//base:base",
                    "//base/win:pe",
                    "//build/rust:cxx_cppdeps_lib",
                ],
                "private": ["//base:cityhash"],
            },
            "//ipc:ipc": {"contains": []},
        }
        archive = "obj/base/libbase.a"
        inputs = {
            archive,
            "obj/build/rust/libcxx_cppdeps_lib.a",
            "obj/build/rust/cxx_cppdeps_lib/cxx.o",
            "obj/base/cityhash/cityhash.o",
            "obj/base/base_extra/time.o",
        }
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            rule = out / "obj/base/base.ninja"
            rule.parent.mkdir(parents=True)
            empty = f"build {archive}: alink | ../lib/libbase-c160.dll.a || deps\n"
            rule.write_text(empty)
            check_graph.check_sdk_targets(out, inputs, libraries)
            (out / archive).write_bytes(b"!<arch>\n")
            check_graph.check_sdk_targets(out, inputs, libraries)
            for obj in ("obj/base/win/pe/pe.o", "obj/ipc/ipc/ipc.o"):
                with self.subTest(obj=obj), self.assertRaisesRegex(ValueError, obj):
                    check_graph.check_sdk_targets(out, inputs | {obj}, libraries)
            for bad in ("", empty * 2, empty.replace("alink |", "alink obj/p.o |")):
                rule.write_text(bad)
                with self.assertRaisesRegex(ValueError, archive):
                    check_graph.check_sdk_targets(out, inputs, libraries)
            rule.write_text(empty)
            (out / archive).write_bytes(b"!<arch>\nmember.o")
            with self.assertRaisesRegex(ValueError, archive):
                check_graph.check_sdk_targets(out, inputs, libraries)

    def test_qt_chromium_sources(self):
        paths = {
            "obj/chrome/common/url_constants/webui_url_constants.o",
            "obj/components/security_interstitials/core/core/pref_names.o",
            "obj/components/security_interstitials/core/core/ssl_error_options_mask.o",
            "obj/ui/webui/webui/mojo_web_ui_controller.o",
            "obj/ui/webui/webui/webui_util.o",
            "../chromium/extensions/browser/zipfile_installer.cc",
            "obj/chrome/common/mojo_bindings/webrtc_logging.mojom.o",
            "obj/chrome/common/mojo_bindings_shared_cpp_sources/webrtc_logging.mojom-shared.o",
        }
        check_graph.check_qt_chromium_sources(paths)
        for path in paths:
            name = Path(path).stem
            duplicate = f"obj/qtcore/qtwebengine_sources/{name}.o"
            for bad in (paths - {path}, paths | {duplicate}):
                with self.subTest(path=path), self.assertRaisesRegex(ValueError, name):
                    check_graph.check_qt_chromium_sources(bad)
            if "webrtc_logging" in name:
                qt = path.replace("obj/chrome/", "obj/qtwebengine/")
                with self.assertRaisesRegex(ValueError, name):
                    check_graph.check_qt_chromium_sources(paths | {qt})

    def test_qt_extension_sources(self):
        paths = {
            f"obj/{owner}/browser/extensions/api/api_registration/generated_api_registration.o"
            for owner in ("chrome", "qtwebengine")
        }
        check_graph.check_qt_extensions(paths)
        for path in paths:
            with self.assertRaisesRegex(ValueError, "extension registry"):
                check_graph.check_qt_extensions(paths - {path})
        with self.assertRaisesRegex(ValueError, "Chrome desktop"):
            check_graph.check_qt_extensions(paths | {"obj/chrome/browser/ai/features/features.o"})
        with self.assertRaisesRegex(ValueError, "extension schema"):
            check_graph.check_qt_extensions(
                paths | {"obj/chrome/common/extensions/api/generated_api_types/tabs.o"}
            )

    def test_qt_profile_and_permission_objects(self):
        provider = "obj/components/os_crypt/async/browser/dpapi_key_provider/dpapi_key_provider.o"
        qt_objects = (
            "obj/qtcore/qtwebengine_spellcheck_sources/spell_check_host_chrome_impl.o",
            "obj/qtcore/qtwebengine_spellcheck_sources/spelling_request.o",
            "obj/qtcore/qtwebengine_sources/window_capture_win.o",
            "obj/qtcore/devtools_sources/visual_logging.o",
        )
        rule = (
            "build ./QtWebEngineCore.dll: solink "
            + " ".join(qt_objects) + " "
            + provider
            + " "
            + " ".join(
                f"obj/chrome/browser/profiles/profile/{name}.o"
                for name in (
                    "profile",
                    "profile_selections",
                    "profile_keyed_service_factory",
                )
            )
            + " "
            + " ".join(
                f"obj/chrome/common/extensions/extensions/chrome_{name}.o"
                for name in (
                    "api_permissions",
                    "permission_message_provider",
                    "permission_message_rules",
                )
            )
        )
        check_graph.check_qt_objects(rule)
        for path in qt_objects:
            for bad in (rule.replace(path, "") + " | " + path, rule + " " + path):
                with self.subTest(path=path), self.assertRaisesRegex(ValueError, "exactly one Qt object"):
                    check_graph.check_qt_objects(bad)
        for bad in (
            rule.replace(provider, "") + " | " + provider,
            rule + " " + provider,
            rule.replace("/profile.o", "/other.o")
            + " | obj/chrome/browser/profiles/profile/profile.o",
            rule + " obj/qtcore/qtwebengine_sources/chrome_api_permissions.o",
            rule + " obj/chrome/browser/profiles/profile/profile_selections.o",
        ):
            with self.assertRaisesRegex(ValueError, "exactly one Chromium object"):
                check_graph.check_qt_objects(bad)

    def test_exact_import_paths(self):
        names = check_graph.REQUIRED | {"libthird_party_abseil-cpp_absl-c160.dll.a"}
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            prefix = root / "test prefix"
            imports = {prefix / name for name in names}
            paths = " ".join(path.as_posix().replace(" ", "$ ") for path in imports)
            system = " ".join(check_graph.MEDIA_LIBS | check_graph.SYSTEM_LIBS)
            rule = f"  libs = {paths} {system}\n"
            self.assertEqual(check_graph.check_link(rule, imports), names)
            with self.assertRaisesRegex(ValueError, "wrong SDK import paths"):
                check_graph.check_link(rule.replace("test$ prefix", "fixture"), imports)
            with self.assertRaisesRegex(ValueError, "wrong engine generation"):
                check_graph.check_link(rule.replace("absl-c160", "absl-c159"))

    def test_application_link(self):
        libs = " ".join(check_graph.REQUIRED)
        media = " ".join(check_graph.MEDIA_LIBS | check_graph.SYSTEM_LIBS)
        rule = f"build app: link | {libs}\n  libs = {libs} {media}\n"
        self.assertEqual(check_graph.check_link(rule), check_graph.REQUIRED)
        for bad in (
            f"build app: link | {libs}\n  libs = -lz\n",
            f"  libs = {libs} {media} -lv8_monolith\n",
            f"  libs = {libs} {media} libv8-c159.dll.a\n",
        ):
            with self.assertRaises(ValueError):
                check_graph.check_link(bad)

    def test_unbundled_inputs(self):
        inputs = "\n".join(check_graph.REQUIRED)
        for path in (
            "third_party/zlib/google/compression_utils_portable.cc",
            "obj/third_party/zlib/google/libzip.a",
            "third_party/libxml/chromium/xml_writer.cc",
            "obj/third_party/libxml/xml_reader/xml_reader.o",
            "obj/third_party/libxml/libxml_utils.a",
            "third_party/vulkan_memory_allocator/vma.cpp",
            "third_party/webrtc/modules/audio_coding/codecs/opus/opus_interface.cc",
            "gen/shim_headers/zlib_shim/third_party/zlib/zlib.h",
        ):
            inputs += "\n" + path
        check_graph.check_inputs(inputs)
        for path in (
            "third_party/zlib/adler32.c",
            "obj/third_party/zlib/zlib/deflate.o",
            "third_party/zlib/contrib/minizip/unzip.c",
            "obj/third_party/libxml/libxml.a",
            r"obj\third_party\libxml\libxml\parser.o",
            "third_party/libxml/src/xmlreader.c",
            "third_party/libxslt/src/libxslt/transform.c",
            "third_party/brotli/src/c/dec/decode.c",
            "third_party/zstd/src/lib/common/error_private.c",
            "obj/third_party/ffmpeg/ffmpeg/avcodec.o",
            "third_party/pdfium/third_party/libtiff/src/tif_zip.c",
            "obj/third_party/pdfium/third_party/fx_libopenjpeg/j2k.o",
            "third_party/expat/src/expat/lib/xmlparse.c",
            "third_party/harfbuzz/src/src/hb-buffer.cc",
            "base/third_party/double_conversion/double-conversion/strtod.cc",
            "third_party/libpng/png.c",
            "obj/third_party/vulkan-loader/src/loader/loader.o",
        ):
            with self.subTest(path=path), self.assertRaisesRegex(ValueError, "bundled"):
                check_graph.check_inputs(inputs + "\n../" + path)

    def test_system_link_arguments(self):
        flags = check_graph.REQUIRED | check_graph.MEDIA_LIBS | check_graph.SYSTEM_LIBS
        self.assertTrue({"-lxml2", "-lz", "-lminizip", "-lzip", "-lzstd"} <= flags)
        rule = "  libs = " + " ".join(sorted(flags)) + "\n"
        check_graph.check_link(rule)
        for flag in check_graph.SYSTEM_LIBS:
            broken = "  libs = " + " ".join((flags - {flag}) | {flag + "_other"}) + "\n"
            with self.subTest(flag=flag), self.assertRaisesRegex(ValueError, "system"):
                check_graph.check_link(broken)
        with self.assertRaisesRegex(ValueError, "bundled"):
            check_graph.check_link("build app: link obj/third_party/zlib/libzlib.a\n" + rule)

    def test_qt_media_link_uses_exported_arguments(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            out = root / "src/core/Release/AMD64"
            out.mkdir(parents=True)
            rule = out / "obj/qtcore/QtWebEngineCore.ninja"
            rule.parent.mkdir(parents=True)
            rule.write_text(
                "  libs = -ldxgi.lib -lopus prebuilt/libstd.rlib\n"
                "  rlibs = obj/rust/module.rlib\n"
            )
            response = out / "QtWebEngineCore_libs.rsp"
            staged = root / "CMakeFiles_QtWebEngineCore_Release_libs.rsp"
            libs = f'"-ldxgi"\n"-lopus"\n"{out.as_posix()}/prebuilt/libstd.rlib"\n'
            emitted = libs + f'"{out.as_posix()}/obj/rust/module.rlib"\n'
            response.write_text(emitted)
            staged.write_text(emitted)
            with (
                patch.object(check_graph, "check_link"),
                patch.object(check_media.subprocess, "run") as run,
            ):
                _, count = check_media.build(out, "QtWebEngineCore", root, set())
                self.assertEqual(count, 3)
                command = run.call_args.args[0]
                self.assertEqual(command[0], "g++")
                [rsp] = [arg[1:] for arg in command if str(arg).startswith("@")]
                self.assertEqual(Path(rsp).read_text(), libs)
                for bad in (response, staged):
                    bad.write_text(emitted.replace("-ldxgi", "-ldxgi.lib"))
                    with self.assertRaisesRegex(ValueError, "response"):
                        check_media.build(out, "QtWebEngineCore", root, set())
                    bad.write_text(emitted)
                self.assertEqual(run.call_count, 1)

    def test_pdfium_system_lcms(self):
        libs = " ".join(check_graph.REQUIRED | check_graph.MEDIA_LIBS)
        obj = "obj/third_party/pdfium/third_party/fx_lcms2/cmsio0.o"
        rule = f"build pdf: link {obj}\n  libs = {libs}\n"
        with self.assertRaisesRegex(ValueError, "Little CMS"):
            check_graph.check_link(rule)
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            for name in ("fxcodec/fxcodec", "fpdfapi/page/page"):
                rule = out / f"obj/third_party/pdfium/core/{name}.ninja"
                rule.parent.mkdir(parents=True)
                rule.write_text("defines = -DPDF_ENABLE_V8 -DUSE_SYSTEM_LCMS2\n")
            check_graph.check_pdfium(out)
            rule.write_text("defines = -DUSE_SYSTEM_LCMS2_OTHER\n")
            with self.assertRaisesRegex(ValueError, "USE_SYSTEM_LCMS2"):
                check_graph.check_pdfium(out)

    def test_system_media_links(self):
        libs = " ".join(check_graph.REQUIRED)
        media = "-laom -ldav1d -lavcodec -lavformat -lavutil -lFLAC -lopus -llcms2"
        probe = f"  libs = {libs}\n"
        for flag in media.split():
            rule = probe.rstrip() + " " + media.replace(flag, flag + "_private") + "\n"
            with self.subTest(flag=flag), self.assertRaisesRegex(ValueError, "media"):
                check_graph.check_link(rule)
        self.assertEqual(
            check_graph.check_link(probe, application=False), check_graph.REQUIRED
        )

    def test_inputs(self):
        inputs = "\n".join(
            f"C:\\ucrt64\\lib\\{name}" for name in sorted(check_graph.REQUIRED)
        )
        inputs += "\n../../v8/include/js_protocol.pdl\n../../third_party/electron_node/deps/v8/tools/tickprocessor.mjs"
        check_graph.check_inputs(inputs)
        for library in check_graph.REQUIRED:
            with (
                self.subTest(library=library),
                self.assertRaisesRegex(ValueError, "missing shared"),
            ):
                check_graph.check_inputs(inputs.replace(library, "absent"))
        for invalid in (
            "obj/third_party/protobuf/libprotobuf_lite_library.a",
            "obj/third_party/protobuf/protobuf_full_library/message.o",
            "obj/third_party/protobuf/protoc/main.o",
            "obj/third_party/pdfium/third_party/fx_lcms2/cmsio0.o",
            "third_party/pdfium/third_party/lcms/src/src/cmsio0.c",
            "v8/src/objects.cc",
            "v8/include/v8.h",
            "third_party/electron_node/deps/v8/src/x.cc",
            "libv8_monolith.a",
            "libbase-c159.dll.a",
            "libv8_libplatform-c140.dll.a",
            "vk_swiftshader_icd.json",
            "vk_swiftshader.dll",
            "vulkan-1.dll",
        ):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                check_graph.check_inputs(inputs + "\n../../" + invalid)

    def test_flags(self):
        config = {
            "flags": {
                "v8_embedder_data_array_size": 40,
                "v8_embedder_string": "-electron.27ffcd7390799f67",
            },
            "public_defines": [],
            "private_defines": [],
            "disabled_defines": [],
        }
        expected = dict(
            config,
            runtime="ucrt64",
            revision=REVISION,
            version="16.0.141.27",
            private_defines=["V8_TLS_USED_IN_LIBRARY"],
        )
        check_graph.check_flags(config, expected)
        for key in ("public_defines", "private_defines", "disabled_defines"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                check_graph.check_flags(config, {**expected, key: ["V8_OTHER"]})
        for key in ("version", "revision", "runtime"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                check_graph.check_flags(config, {**expected, key: "unknown"})
        for key, value in (
            ("v8_embedder_data_array_size", 5),
            ("v8_embedder_string", ""),
        ):
            bad = copy.deepcopy(expected)
            bad["flags"][key] = value
            with self.assertRaises(ValueError):
                check_graph.check_flags(config, bad)
            with self.assertRaises(ValueError):
                check_graph.check_flags(bad, bad)


class SharedV8(unittest.TestCase):
    def test_install_and_relocate(self):
        sdk = load_module(V8 / "sdk.py")
        verifier = load_module(V8 / "verify_sdk.py")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            dest, shared = root / "pkg", root / "out"
            (shared / "gen").mkdir(parents=True)
            for name in sdk.LIBRARIES:
                for suffix in (".dll", ".dll.a"):
                    (shared / f"lib{name}-c160{suffix}").write_text(name)
            for name in sdk.TOOLS:
                (shared / f"{name}.exe").write_text(name)
            for name in (
                "snapshot_blob.bin",
                "interface.json",
                "cppgc-interface.json",
            ):
                (shared / name).write_text("{}")
            (shared / "resolved-args.json").write_text(
                json.dumps({"exec_root": root.resolve().as_posix() + "/"})
            )
            for name in (
                "include/v8.h",
                "include/cppgc/heap.h",
                "src/heap/base/stack.h",
            ):
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("// header")
            config = {
                "flags": {"v8_use_perfetto": True},
                "public_defines": [],
                "private_defines": [],
                "disabled_defines": [],
            }
            (shared / "v8-sdk-config.json").write_text(json.dumps(config))
            sdk.install(
                SimpleNamespace(
                    source=root,
                    shared=shared,
                    dest=dest,
                    slot="c160",
                    version="16.0.141.27",
                    revision=REVISION,
                    runtime="ucrt64",
                    chromium_version=VERSION,
                    vendor_sha256=ARCHIVE,
                )
            )
            prefix = dest.rename(root / "relocated")
            path = prefix / "share/v8-c160/build-manifest.json"
            resolved = json.loads((path.parent / "resolved-args.json").read_text())
            self.assertEqual(resolved["exec_root"], "//")
            expected = dict(
                config, version="16.0.141.27", revision=REVISION, runtime="ucrt64"
            )
            output = verifier.verify(path, expected, check_hashes=True)
            self.assertEqual(Path(output["dlls"]["v8"]), prefix / "bin/libv8-c160.dll")
            self.assertFalse(any(prefix.rglob("*monolith*")))
            manifest = json.loads(path.read_text())
            for key in ("slot", "chromium_version", "vendor_archive_sha256"):
                path.write_text(json.dumps({**manifest, key: "wrong"}))
                with self.subTest(key=key), self.assertRaisesRegex(ValueError, key):
                    verifier.verify(path, expected)
            path.write_text(json.dumps(manifest))
            Path(output["dlls"]["v8"]).write_text("changed")
            with self.assertRaisesRegex(ValueError, "checksum"):
                verifier.verify(path, expected, check_hashes=True)


if __name__ == "__main__":
    unittest.main()
