"""Use real file identities to exercise the UCRT64 process audit."""

import ctypes
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import check_modules
import run_tracing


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
            check_modules.check_processes(roles, self.prefix, "c160")
            self.assertEqual(
                [call.args[0] for call in load.call_args_list], [20, 21, 23]
            )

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
