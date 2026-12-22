"""Exercise the UCRT64 SwiftShader packages with small build output fixtures."""

import json
import subprocess
import tempfile
import unittest
from pathlib import Path, PureWindowsPath

REPO = Path(__file__).resolve().parents[2]


def stage(root, name, static=False, recipe=None):
    """Include stale Vulkan files so that a broad install glob fails the test."""
    recipe = recipe or REPO / f"mingw-w64-{name}" / "PKGBUILD"
    script = r"""set -eo pipefail
MINGW_PREFIX=/ucrt64
MINGW_PACKAGE_PREFIX=mingw-w64-ucrt-x86_64
MSYSTEM=UCRT64
source "$1"
if [[ ${_slot:-} == c160 ]]; then
    _integration="$3/mingw-w64-chromium-base-c160"
fi
srcdir="$PWD/src"
pkgdir="$PWD/pkg"
mkdir -p "$srcdir"
cd "$srcdir"
if [[ $_realname == swiftshader ]]; then
    mkdir -p build-UCRT64/Windows "$_realname-$_commit"
    touch build-UCRT64/Windows/libvk_swiftshader.dll "$_realname-$_commit/LICENSE.txt"
    echo '{"ICD":{"library_path":".\\vk_swiftshader.dll"}}' >build-UCRT64/Windows/vk_swiftshader_icd.json
else
    printf '%s\n' "${depends[@]}" >../deps
    mkdir -p out/{gen/ui/gl,locales,resources} "$_src/"{electron,third_party/electron_node}
    touch "$_src/"{LICENSE,electron/LICENSE,third_party/electron_node/LICENSE}
    touch out/{electron.exe,chrome.exe,chrome.dll,chrome_elf.dll,libEGL.dll,libGLESv2.dll}
    touch out/{electron_wer.dll,chrome_wer.dll,chrome_renderer.dll,chrome_proxy.exe,chrome_pwa_launcher.exe}
    touch out/{vk_swiftshader.dll,vk_swiftshader_icd.json,vulkan-1.dll}
    touch out/{chrome_100_percent.pak,chrome_200_percent.pak,resources.pak}
    echo "#define BUILDFLAG_INTERNAL_USE_STATIC_ANGLE() ($2)" >out/gen/ui/gl/buildflags.h
fi
package
"""
    subprocess.run(
        ["bash", "-c", script, "bash", recipe, str(int(static)), REPO],
        cwd=root,
        check=True,
    )
    return root / "pkg/ucrt64"


class SwiftShader(unittest.TestCase):
    def test_driver_manifest(self):
        with tempfile.TemporaryDirectory() as tmp:
            prefix = stage(Path(tmp), "swiftshader")
            manifest = prefix / "share/vulkan/icd.d/vk_swiftshader_icd.json"
            library = PureWindowsPath(
                json.loads(manifest.read_text())["ICD"]["library_path"]
            )
            self.assertFalse(library.is_absolute())
            self.assertTrue(
                (manifest.parent / Path(*library.parts)).samefile(
                    prefix / "bin/vk_swiftshader.dll"
                )
            )

    def test_consumers(self):
        for name in ("chromium", "electron"):
            # The port branch moves the candidates to the package root.
            package = Path(f"mingw-w64-{name}/PKGBUILD")
            previous = REPO / "tests/previous-recipes" / package
            if previous.exists():
                candidate = REPO / package
            else:
                previous = REPO / package
                candidate = REPO / "tests/chromium-160" / name / "PKGBUILD"
            for recipe in (previous, candidate):
                c160 = recipe == candidate
                modes = (False, True) if c160 or name == "chromium" else (False,)
                for static in modes:
                    with self.subTest(recipe=recipe, static=static):
                        self.check_consumer(recipe, name, static, c160)

    def check_consumer(self, recipe, name, static, c160):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            prefix = stage(root, name, static, recipe)
            deps = (root / "deps").read_text().splitlines()
            self.assertIn("mingw-w64-ucrt-x86_64-swiftshader>=2026.10.14-2", deps)
            self.assertIn("mingw-w64-ucrt-x86_64-vulkan-loader", deps)
            for file in (
                "vk_swiftshader.dll",
                "vulkan-1.dll",
                "vk_swiftshader_icd.json",
            ):
                self.assertEqual(list(prefix.rglob(file)), [])
            for file in ("libEGL.dll", "libGLESv2.dll"):
                self.assertEqual((prefix / "lib" / name / file).is_file(), not static)
            if c160:
                hook = f"mingw-w64-ucrt-x86_64-{name}-sandbox-c160.hook"
                contents = (root / "pkg/usr/share/libalpm/hooks" / hook).read_text()
                self.assertIn(f"Target = ucrt64/lib/{name}/*", contents.splitlines())
                self.assertIn(
                    f"Exec = /ucrt64/share/chromium-base-c160/bin/sandbox-access.exe {name}",
                    contents.splitlines(),
                )
                self.assertNotIn("--no-sandbox", (prefix / "bin" / name).read_text())


if __name__ == "__main__":
    unittest.main()
