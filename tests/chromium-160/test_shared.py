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

import check_electron
import check_graph

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
V8 = REPO / "mingw-w64-v8-c160"
BASE = REPO / "mingw-w64-chromium-base-c160"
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
        """,
        ],
        cwd=directory,
        text=True,
    )
    return [line.split(" ", 1) for line in fields.splitlines()]


class SharedSources(unittest.TestCase):
    def test_recipes_use_one_archive_and_pinned_local_inputs(self):
        for directory in (BASE, V8, HERE / "chromium", HERE / "electron"):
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
                    if digest != "dep" and "://" not in path:
                        self.assertEqual(
                            hashlib.sha256((directory / path).read_bytes()).hexdigest(),
                            digest,
                            path,
                        )
                deps = [path for kind, path in sources if kind == "dep"]
                if directory != V8:
                    self.assertIn("mingw-w64-ucrt-x86_64-v8-c160=16.0.141.27", deps)
                if directory.parent == HERE:
                    self.assertIn(
                        f"mingw-w64-ucrt-x86_64-chromium-base-c160={VERSION}", deps
                    )
                    self.assertIn(
                        'source "${_integration}/prepare.sh"',
                        (directory / "PKGBUILD").read_text(),
                    )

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


class ElectronBuild(unittest.TestCase):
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


class LinkGraph(unittest.TestCase):
    def test_application_link(self):
        libs = " ".join(check_graph.REQUIRED)
        rule = f"build app: link | {libs}\n  libs = {libs}\n"
        self.assertEqual(check_graph.check_link(rule), check_graph.REQUIRED)
        for bad in (
            f"build app: link | {libs}\n  libs = -lz\n",
            f"  libs = {libs} -lv8_monolith\n",
            f"  libs = {libs} libv8-c159.dll.a\n",
        ):
            with self.assertRaises(ValueError):
                check_graph.check_link(bad)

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
