"""Use real file identities to exercise the UCRT64 process audit."""

import ctypes
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import check_modules
import run_browser
import run_tracing


class ChromiumPage(unittest.TestCase):
    def trace(self, *pids):
        return [
            {"method": "Page.loadEventFired"},
            {"method": "Tracing.dataCollected", "params": {"value": [
                {"name": "unrelated", "cat": "blink.user_timing", "pid": 88},
                *[{"name": run_browser.MARK, "cat": "blink.user_timing", "pid": pid}
                  for pid in pids],
            ]}},
        ]

    def test_selects_page_instead_of_spare_renderer(self):
        processes = [
            {"type": "renderer", "id": 91},
            {"type": "browser", "id": 10},
            {"type": "renderer", "id": 43},
            {"type": "GPU", "id": 22},
        ]
        self.assertEqual(run_browser.page_pid(self.trace(43), processes), 43)
        for pids in ((), (43, 91), (10,), (99,)):
            with self.subTest(pids=pids), self.assertRaises(ValueError):
                run_browser.page_pid(self.trace(*pids), processes)

    def test_exact_engine_revision(self):
        check_modules.check_version("c160", "160.0.8195.45")
        for version in ("160.0.8195.46", "160.0.0.0", "159.0.8195.45", "160.0.8195.450"):
            with self.subTest(version=version), self.assertRaises(ValueError):
                check_modules.check_version("c160", version)
        check_modules.check_version("c140", "140.0.7339.225")

    def test_trace_loss_is_fatal(self):
        page = Mock()
        page.call.return_value = {}
        page.wait.return_value = {"dataLossOccurred": True}
        with self.assertRaisesRegex(ValueError, "Incomplete renderer trace"):
            run_browser.trace_page(page)
        page.call.assert_called_with("Tracing.end")

    def test_renderer_dll_identity(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            installed = root / "lib chromium"
            installed.mkdir()
            shared = installed / "chrome.dll"
            separate = installed / "chrome_renderer.dll"
            shared.write_bytes(b"browser")
            separate.write_bytes(b"renderer")
            for enabled, expected, other in ((True, separate, shared), (False, shared, separate)):
                modules = {expected.name: str(expected)}
                run_browser.check_renderer(modules, installed, enabled)
                private = root / expected.name
                private.write_bytes(expected.read_bytes())
                for bad in ({}, {other.name: str(other)}, {expected.name: str(private)},
                            {**modules, other.name: str(other)}):
                    with self.subTest(modules=bad), self.assertRaises(ValueError):
                        run_browser.check_renderer(bad, installed, enabled)

    @patch("run_browser.exercise")
    def test_c160_exercises_both_modes_in_fresh_profiles(self, exercise):
        run_browser.run(Path("chrome.exe"), Path("bin"), "c160")
        calls = [call.args for call in exercise.call_args_list]
        self.assertEqual([args[4] for args in calls], [True, False])
        self.assertNotEqual(calls[0][2], calls[1][2])
        exercise.reset_mock()
        run_browser.run(Path("chrome.exe"), Path("bin"), None)
        self.assertIsNone(exercise.call_args.args[4])
        exercise.assert_called_once()


class ModuleSnapshot(unittest.TestCase):
    @patch("run_tracing.time.sleep")
    def test_retry_only_bad_length(self, sleep):
        invalid = ctypes.c_void_p(-1).value
        for error, attempts in ((24, 20), (5, 1)):
            kernel = Mock()
            kernel.CreateToolhelp32Snapshot.return_value = invalid
            with (
                self.subTest(error=error),
                patch.object(ctypes, "get_last_error", return_value=error, create=True),
                patch.object(ctypes, "WinError", side_effect=OSError, create=True),
                self.assertRaises(OSError),
            ):
                run_tracing.module_snapshot(kernel, 42)
            self.assertEqual(kernel.CreateToolhelp32Snapshot.call_count, attempts)
        self.assertEqual(sleep.call_count, 19)

    @patch("run_tracing.time.sleep")
    def test_module_list_changed(self, sleep):
        kernel = Mock()
        kernel.CreateToolhelp32Snapshot.side_effect = [ctypes.c_void_p(-1).value, 123]
        with patch.object(ctypes, "get_last_error", return_value=24, create=True):
            self.assertEqual(run_tracing.module_snapshot(kernel, 42), 123)
        sleep.assert_called_once()


class SharedModules(unittest.TestCase):
    codecs = (
        "libaom.dll",
        "libdav1d-7.dll",
        "avcodec-63.dll",
        "avformat-63.dll",
        "avutil-61.dll",
        "libopus-0.dll",
        "libflac.dll",
        "liblcms2-2.dll",
    )

    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        root = Path(scratch.name)
        self.prefix = root / "system bin"
        self.prefix.mkdir()
        self.modules = {}
        for stem in ("base", "ipc", "mojo_core_embedder", "libv8", "base_i18n"):
            file = self.prefix / f"{stem}-c160.dll"
            file.write_bytes(stem.encode())
            self.modules[file.name] = str(file)
        for name in self.codecs:
            file = self.prefix / name
            file.write_bytes(name.encode())
            self.modules[name] = str(file)
        self.modules["kernel32.dll"] = str(root / "kernel32.dll")

    def test_all_processes(self):
        roles = {"browser": 20, "renderer": 21, "GPU": 23}
        with patch.object(
            check_modules, "loaded_modules", return_value=self.modules
        ) as load:
            snapshots = check_modules.check_processes(roles, self.prefix, "c160")
            self.assertIs(snapshots["renderer"], self.modules)
            self.assertEqual(
                [call.args[0] for call in load.call_args_list], [20, 21, 23]
            )

    def test_browser_uses_marked_renderer_and_its_snapshot(self):
        executable = self.prefix.parent / "lib" / "chromium" / "chrome.exe"
        executable.parent.mkdir(parents=True)
        processes = [{"type": kind, "id": pid} for kind, pid in (
            ("browser", 20), ("renderer", 21), ("GPU", 23), ("renderer", 35)
        )]
        gpu = self.modules.copy()
        for name in ("vk_swiftshader.dll", "vulkan-1.dll"):
            path = executable.parents[2] / "bin" / name
            path.parent.mkdir(exist_ok=True)
            path.touch()
            gpu[name] = str(path)
        for separate, name in ((True, "chrome_renderer.dll"), (False, "chrome.dll")):
            dll = executable.parent / name
            dll.touch()
            renderer = {**self.modules, name: str(dll)}
            snapshots = {20: self.modules, 35: renderer, 23: gpu}
            with patch.object(check_modules, "loaded_modules", side_effect=snapshots.__getitem__) as load:
                run_browser.check_dlls(processes, executable, self.prefix, "c160", 35, separate)
                self.assertEqual(load.call_count, 3)

    def test_missing_and_duplicate_process(self):
        for renderer in (0, 20):
            with self.assertRaisesRegex(ValueError, "separate live processes"):
                check_modules.check_processes(
                    {"browser": 20, "renderer": renderer}, self.prefix, "c160"
                )

    def test_missing_or_mixed_slot(self):
        with self.assertRaisesRegex(ValueError, "missing"):
            check_modules.verify("renderer", self.modules, self.prefix, "c159")
        self.modules["base-c159.dll"] = str(self.prefix / "base-c159.dll")
        with self.assertRaisesRegex(ValueError, "expected c160"):
            check_modules.verify("renderer", self.modules, self.prefix, "c160")

    def test_renderer_requires_system_codecs(self):
        for name in self.codecs:
            with self.subTest(name=name):
                modules = self.modules.copy()
                del modules[name]
                check_modules.verify("browser", modules, self.prefix, "c160")
                with self.assertRaisesRegex(ValueError, "codec"):
                    check_modules.verify("renderer", modules, self.prefix, "c160")
                private = self.prefix.parent / name
                private.write_bytes((self.prefix / name).read_bytes())
                modules[name] = str(private)
                with self.assertRaisesRegex(ValueError, "codec"):
                    check_modules.verify("renderer", modules, self.prefix, "c160")

    def test_mixed_ffmpeg_versions(self):
        self.modules["avcodec-62.dll"] = str(self.prefix / "avcodec-62.dll")
        with self.assertRaisesRegex(ValueError, "one renderer codec avcodec"):
            check_modules.verify("renderer", self.modules, self.prefix, "c160")

    def test_xml_and_zlib_must_come_from_the_prefix(self):
        names = ("libxml2-16.dll", "zlib1.dll")
        for name in names:
            (self.prefix / name).write_bytes(name.encode())
        modules = {name: str(self.prefix / name) for name in names}

        def verify(files):
            check_modules.verify_libraries("probe", files, self.prefix, ("libxml2", "zlib1"))

        verify(modules)
        for name in names:
            copy = self.prefix.parent / name
            copy.write_bytes((self.prefix / name).read_bytes())
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, "Private"):
                verify({**modules, name: str(copy)})
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, "Expected one"):
                verify({n: path for n, path in modules.items() if n != name})
        with self.assertRaisesRegex(ValueError, "Expected one"):
            verify({**modules, "libxml2-2.dll": str(self.prefix / "libxml2-2.dll")})

    def test_private_copy_with_identical_bytes(self):
        name = "base_i18n-c160.dll"
        private = self.prefix.parent / name
        private.write_bytes((self.prefix / name).read_bytes())
        self.modules[name] = str(private)
        with self.assertRaisesRegex(ValueError, "expected c160"):
            check_modules.verify("GPU", self.modules, self.prefix, "c160")
        private.unlink()
        private.hardlink_to(self.prefix / name)
        self.assertEqual(
            check_modules.verify("GPU", self.modules, self.prefix, "c160"), 5
        )


if __name__ == "__main__":
    unittest.main()
