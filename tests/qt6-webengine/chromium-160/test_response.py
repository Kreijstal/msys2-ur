"""Small MinGW response-file checks independent of a Chromium checkout."""

import tempfile
import unittest
from pathlib import Path

import response_files as rsp


class Responses(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.out = Path(tmp.name).resolve()
        target_dir = self.out / "obj/qtcore"
        target_dir.mkdir(parents=True)
        self.rule = target_dir / "QtWebEngineCore.ninja"
        self.libraries = " ".join(
            f"E$:/test$ prefix/lib/lib{name}-c160.dll.a"
            for name in (
                "base",
                "ipc",
                "mojo_core_embedder",
                "v8",
                "v8_libplatform",
                "v8_libbase",
                "v8_libperfetto",
            )
        )

    def render(self, libs):
        self.rule.write_text(
            "build ./QtWebEngineCore.dll ./QtWebEngineCore.dll.TOC: solink "
            "obj/qt$ core.o obj/qt.a | libs.txt || generated\n"
            f"  libs = -licuuc {libs}\n"
            "  ldflags = -LE$:/system$ libraries -Wl,-nxcompat\n"
            "  rlibs = rust/example.rlib\n"
        )
        return rsp.export(self.out, "QtWebEngineCore")

    def test_export(self):
        stamp = self.render(self.libraries)
        self.assertIn("obj/qt$ core.o obj/qt.a | libs.txt || generated", stamp)

        def lines(key):
            return (self.out / f"QtWebEngineCore_{key}.rsp").read_text().splitlines()

        self.assertEqual(lines("ldir"), ['"-LE:/system libraries"'])
        self.assertEqual(lines("lflags"), ['"-Wl,-nxcompat"'])
        self.assertIn('"E:/test prefix/lib/libv8-c160.dll.a"', lines("libs"))
        self.assertEqual(
            lines("libs")[-1], f'"{self.out.as_posix()}/rust/example.rlib"'
        )
        self.assertEqual(lines("objects"), [f'"{self.out.as_posix()}/obj/qt core.o"'])

    def test_reject_wrong_linkage(self):
        for libs in (
            self.libraries.replace("libbase-c160", "libbase-c159"),
            self.libraries.replace("libipc-c160", "libunrelated-c160"),
            self.libraries + " libv8_monolith.a",
            self.libraries + " -lv8_monolith",
            self.libraries + " $unexpanded/libfoo.a",
        ):
            with self.subTest(libs=libs), self.assertRaises(ValueError):
                self.render(libs)

    def test_linker_rule(self):
        path = self.out / "toolchain.ninja"
        path.write_text(f"rule solink\n  rspfile_content = {rsp.EXPECTED}\n")
        rsp.verify_toolchain(self.out)
        path.write_text("rule solink\n  rspfile_content = ${in}\n")
        with self.assertRaisesRegex(ValueError, "link rule"):
            rsp.verify_toolchain(self.out)


if __name__ == "__main__":
    unittest.main()
