"""Small MinGW response-file checks independent of a Chromium checkout."""

import tempfile
import unittest
from pathlib import Path

import check_generated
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

    def test_mingw_library_names(self):
        self.render(self.libraries + " -luser32.lib -ldxgi.lib -luser32 -llibthing")
        lines = (self.out / "QtWebEngineCore_libs.rsp").read_text().splitlines()
        self.assertEqual(
            lines[-5:-1], ['"-luser32"', '"-ldxgi"', '"-luser32"', '"-llibthing"']
        )
        self.assertIn('"E:/test prefix/lib/libv8-c160.dll.a"', lines)
        self.assertTrue(lines[-1].endswith('rust/example.rlib"'))

    def test_reject_wrong_linkage(self):
        for libs in (
            self.libraries.replace("libbase-c160", "libbase-c159"),
            self.libraries.replace("libipc-c160", "libunrelated-c160"),
            self.libraries + " libv8_monolith.a",
            self.libraries + " -lv8_monolith",
            self.libraries + " -lv8_monolith.lib",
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

    def test_build_every_required_output(self):
        inputs = "\n".join(check_generated.REQUIRED)
        planned = check_generated.generated(inputs)
        self.assertEqual(check_generated.REQUIRED.difference(planned), set())
        with self.assertRaisesRegex(ValueError, "Missing Qt targets"):
            check_generated.generated(inputs.replace("gen/chrome/", "other/"))

    def test_single_webrtc_logging_schema(self):
        inputs = "\n".join(check_generated.REQUIRED)
        name = "gen/chrome/common/media/webrtc_logging.mojom.h"
        self.assertIn(name, check_generated.generated(inputs))
        with self.assertRaisesRegex(ValueError, "Missing Qt targets"):
            check_generated.generated(inputs.replace(name, ""))
        with self.assertRaisesRegex(ValueError, "Duplicate Qt WebRTC"):
            check_generated.generated(
                inputs + "\ngen\\qtwebengine\\common\\media\\webrtc_logging.mojom.cc"
            )

    def test_single_clipboard_backend(self):
        win32 = "ui/base/clipboard/clipboard_win.cc\nui/base/clipboard/clipboard_util_win.cc"
        check_generated.check_clipboard(win32)
        with self.assertRaisesRegex(ValueError, "Missing Chromium Win32"):
            check_generated.check_clipboard("src/core/clipboard_qt.cpp")
        for source in (
            "clipboard_qt.cpp",
            "clipboard_util_win.cpp",
            "moc_clipboard_change_observer.cpp",
        ):
            with self.assertRaisesRegex(ValueError, "Duplicate Qt clipboard"):
                check_generated.check_clipboard(win32 + "\nsrc\\core\\" + source)

    def test_vulkan_sources_and_flags(self):
        on = "#define BUILDFLAG_INTERNAL_ENABLE_VULKAN() (1)\n"
        for header in check_generated.VULKAN_HEADERS:
            path = self.out / header
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(on)
        rule = (
            "defines = -DVK_USE_PLATFORM_WIN32_KHR\n"
            "build obj/qtcore/QtWebEngineCore/native_skia_output_device_vulkan.o: cxx device.cpp\n"
        )
        self.rule.write_text(rule)
        check_generated.check_vulkan(self.out)
        for header in check_generated.VULKAN_HEADERS:
            path = self.out / header
            path.write_text(on.replace("(1)", "(0)"))
            with self.assertRaisesRegex(ValueError, "Vulkan disabled"):
                check_generated.check_vulkan(self.out)
            path.write_text(on)
        for item in (
            "-DVK_USE_PLATFORM_WIN32_KHR",
            "native_skia_output_device_vulkan.o",
        ):
            self.rule.write_text(rule.replace(item, ""))
            with self.assertRaisesRegex(ValueError, "QtWebEngineCore lacks"):
                check_generated.check_vulkan(self.out)


if __name__ == "__main__":
    unittest.main()
