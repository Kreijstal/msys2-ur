"""Use real file identities to exercise the UCRT64 process audit."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import check_modules


class SharedModules(unittest.TestCase):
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
        for name in ("libaom.dll", "libdav1d-7.dll"):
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
        for name in ("libaom.dll", "libdav1d-7.dll"):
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
