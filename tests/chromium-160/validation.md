# Chromium 160 source integration results

The Windows 11 UCRT64 runs on 22 and 23 December 2026 built and installed both
shared SDKs. Chromium, Electron and Qt WebEngine all selected the same
SDKs. The full applications still need to link and run. The test hosts
exercise only the components described below.

## What the three builds share

The conformance check passed for Chromium, Electron, Qt WebEngineCore and
the Qt URL test. It checked the paths of all 44 installed import libraries,
150 V8 settings, the V8 header definitions and four SDK generator programs.
Chromium's renderer DLL has the same import list as its browser DLL. Qt
links one copy of each of the six checked profile and permission objects
and one Windows DPAPI key provider.
The SDK input check found zero mismatches across 5,652 source and 1,552
generated files for each consumer. The generated product version and
build date headers are allowed to vary.

The installed base manifest identified 135 GN targets supplied by the
SDK after excluding the Rust C++ bridge. None of the four Ninja input
lists contained a private object for those targets. Each listed 23
corresponding static archives. All 92 archive rules had zero explicit
inputs and the files contained only the eight-byte archive signature.
The `--prefix` check verifies both the rules and any existing files.

The following command compares direct C and C++ source paths in seven GN
targets after expanding the jumbo actions. The table excludes generated
sources and headers. Equal source bytes alone do not guarantee compatible
objects. The production builds still compile Blink and content separately.

```sh
out=native-qt/real/qt-build/src/core/Release/AMD64
python -B port/tests/chromium-160/compare_sources.py --chromium native-chromium/out --electron native-electron/out --qt "$out" --report differences.json
```

| Target | Same in all three | Different or absent |
| --- | ---: | ---: |
| URL | 21 | 6 |
| Net | 599 | 3 |
| Content browser | 1,026 | 39 |
| Content renderer | 68 | 4 |
| Blink core | 2,452 | 73 |
| Blink platform | 586 | 6 |
| Blink modules | 9 | 0 |
| **Total** | **4,761** | **131** |

Of the 131 differences, 112 were specific to Electron and 14 to Qt.
All three products differed on the other five inputs. This is a sample
of the named targets. For example, Blink modules depends on many more
targets that compile their own sources.

### Native source inventory

The full application graphs list 37,282 native source inputs under the
Chromium checkout for Chromium, 28,885 for Electron and 28,426 for Qt.
All 94,593 path and content hashes matched between Linux and Windows.
The comparison uses unique file paths per product. It excludes generated
files outside the source tree, headers and the separate Qt frontend.

| Inputs present in all three graphs | Common paths | Byte-identical | Different |
| --- | ---: | ---: | ---: |
| C, C++ and assembly | 24,014 | 23,799 | 215 |
| Rust | 3,884 | 3,884 | 0 |
| Total | 27,898 | 27,683 | 215 |

Of the 215, Electron changed 174, Qt changed 28 and both changed 13.
Another 41 paths appeared in only two graphs with different contents.
The 256 paths with differences all occur in the Electron or Qt patch
lists or in Qt's replacement profile. This checks which files changed.
It does not establish that compiled objects are interchangeable.

```sh
out=native-qt/real/fresh34/src/core/Release/AMD64
python -B -u port/tests/chromium-160/compare_sources.py --all-inputs --chromium native-chromium/fix33 --electron native-electron/fix34 --qt "$out" --report link39/windows-full.json --expect 0840b49314fd174a3d0c31fc92bf9bab00427df0a6478b4933129da2dce70a0b
```

## Reproduce the checks

The [source instructions](README.md) describe how to prepare the trees.
In the recorded Windows working directory, `port` holds the recipes,
`native-chromium` and `native-electron` hold the corresponding prepared
sources and GN outputs, and `native-qt/qt-cmake` holds the Qt checkout.
The Qt URL and Mojo outputs are in `native-qt/url-out` and
`native-qt/mojo-out`. See the [Qt instructions](../../mingw-w64-qt6-webengine/README.md)
for the individual test builds.

### Application recipes on `mingw/160`

The three top-level application recipes passed UCRT64 source verification
and dependency resolution against the installed SDKs. The checks verified
1 Chromium, 13 Electron and 69 Qt checksums. Each recipe also pinned the
two Microsoft Git inputs. Both commits were present in the source cache
for each recipe. The generated package metadata selected
`chromium-base-c160>=160.0.8195.45-19` at build time.

```sh
set -e
for recipe in mingw-w64-{chromium,electron,qt6-webengine}; do
  (
    set -e
    cd "$recipe"
    MINGW_ARCH=ucrt64 makepkg-mingw --verifysource --holdver --noconfirm
    MINGW_ARCH=ucrt64 makepkg-mingw --printsrcinfo
    source PKGBUILD
    pacman -T "${depends[@]}" "${makedepends[@]}"
    git --git-dir=multimedia-redirection rev-parse --verify "$_mmr_commit^{commit}"
    git --git-dir=webauthn rev-parse --verify "$_webauthn_commit^{commit}"
  )
done
```

With a fresh extraction of the source archive, both replay scripts passed.
The tab strip model, sandbox utility and its test, WebNN platform functions
and Blink string implementation matched the corresponding prepared files.

### Package builds and installed SDKs

The producer commands below resumed prepared source directories. Install
V8 before building chromium-base. The V8 build produced shared objects
and tools. This slot omits the static V8 monolith. Both package builds
passed. The installed V8 test passed the embedder, CppGC, stack scanning,
tracing and snapshot checks. Pacman reported 6,294 V8 files and 6,701
base files at revision 19 with zero altered files.

The base package gained the paint patch in revision 2, the ANGLE path
fix in revision 3, the DirectComposition declaration in revision 4,
the D3D11On12 fix in revision 5 and the FFmpeg and sandbox fixes in
revision 6. Every rebuild passed the four smoke tests. The first six archives
contained 6,014 payload files. The SDK manifest and all import libraries
matched byte for byte. All 40 DLLs and four executables matched after
excluding the PE timestamp and checksum fields. The only other changes
were `integration/mingw-chromium.patch` in revisions 2, 4, 5 and 6 and
`integration/mingw-angle.patch` in revision 3.

Revision 7 added `bin/sandbox-access.exe` under the SDK share directory
and updated `integration/prepare.sh`. The archive contains 6,015 payload
files. All previous binaries passed the same comparison. The Windows host
started with revision 1, applied the common fixes in each prepared tree
and upgraded the installed package through revision 7.

Revision 8 carries the sandbox environment, WebNN and Blink changes.
The source checks passed for all 34 base and 70 Qt inputs. The rebuilt
package passed the four smoke checks and the runtime access tests.
Comparing the 6,015 payload files to revision 7 showed the new
`integration/mingw-chromium.patch` and only PE timestamp or checksum
differences in the 40 DLLs and five tools. All import libraries matched.
Revision 9 adds the split-tab fix and revision 10 extends it to saved
groups. Revision 11 updates the system FFmpeg decoder lookup. Revision
12 fixes the discardable memory byte counter. Comparing each build to
the previous revision gave the same result. For revisions 11 and 12,
only the integration patch changed among the 6,015 files after
normalizing PE timestamps and checksums. All 40 import libraries matched
byte for byte. Revision 13 adds the four jumbo fixes described below.
The same comparison against revision 12 passed. Clean replays for
Electron and Qt reproduced all four corrected files in both trees.
Revision 14 fixes 11 more files. Both clean replays matched those files
and the only payload change from revision 13 after normalizing PE
timestamps and checksums was the common Chromium patch. The four graph
checks and isolated pacman install and upgrade passed again.

Revision 15 fixes the MSVC-only `/wd4065` switch on Blink's generated
CSS sources. All three of the failing Electron objects compiled after GN
regenerated the MinGW rules. The two clean source replays reproduced
the updated BUILD.gn. Scanning the compiler flags of linked objects in
freshly generated graphs on Linux found no MSVC switches in 6,468
Chromium, 3,891 Electron and 3,856 Qt rules. The graph test now checks
this Blink rule on all three products. All 34 base source checks passed.
Comparing the 6,015 files against revision 14 gave identical import
libraries and only a changed Chromium patch after PE normalization.

```sh
ninja -C native-electron/out -j2 -k 2 obj/third_party/blink/renderer/core/core_generated_cc_only/{css_primitive_value_unit_trie,css_property_keywords,cssom_keywords}.o
(cd mingw-w64-chromium-base-c160 && MINGW_ARCH=ucrt64 makepkg-mingw --verifysource --noconfirm)
python3 -B tests/chromium-160/test_shared.py
```

Revision 16 fixes the missing `DXProgrammableCapture.h` header in Dawn.
The MinGW build now omits the optional UWP and XAML surfaces. It retains
the separately guarded Win32 HWND path. All three applications compiled
`ProcTable`, `Device` and `Surface` on Windows. The graph check rejects
`DAWN_USE_WINDOWS_UI` and verifies that OpenGL and Vulkan are enabled.
Both clean source replays reproduced the new Dawn rule. All 34 source
checks and four SDK smoke tests passed. Of 6,015 payload files, only
`integration/mingw-dawn.patch` changed from revision 15 after excluding
PE timestamps and checksums. The isolated install and upgrade passed.
Pacman found all 70 distinct build and runtime requirements.

Revision 17 restores the [WebNN procedure table](#webnn-and-litert) for
LiteRT. Both clean source replays matched the fork's WebNN build rules
and implementation. All 34 source checks and four SDK smoke tests passed.
Comparing the 6,015 files against revision 16 after normalizing PE
timestamps and checksums found only the change to
`integration/mingw-chromium.patch`. The isolated install and upgrade
passed again, with all 70 build and runtime requirements satisfied.

Revision 18 fixes [Little CMS selection in PDFium](#pdfium-and-little-cms).
All 34 source checks and four SDK smoke tests passed. The only payload
change after normalizing PE timestamps and checksums was
`integration/mingw-pdfium.patch`. All 40 import libraries matched.
The installed packages passed `pacman -Qkk` and the isolated sandbox
installation and upgrade test.

The revision 18 checks passed all 57 Linux integration tests and the
48-test Windows subset. The four Windows graphs passed with the same
44 import libraries and all 150 V8 settings.

Revision 19 fixes the [separate renderer link](#separate-renderer-link).
The clean Electron and Qt source replays reproduced the expected build
rules, including Electron's own resource changes. The 34 source checks,
four SDK smoke tests and sandbox file selection test passed. The only
change to the 6,015 installed files compared with revision 18 was
`integration/mingw-chromium.patch` after excluding PE timestamps and
checksums. All 40 import libraries matched byte for byte.
The installed packages passed `pacman -Qkk` and the isolated sandbox
installation and upgrade test. The Linux suite passed all 59 tests
and the Windows subset passed all 50. The 14 live module audit tests
passed on both hosts. The four regenerated graphs shared all 44 import
libraries and 150 V8 settings. Both source inventories matched revision 18.

The fresh GN directories below use each product's normal arguments.
Build all four installed SDK generators before checking their bytes.

```sh
out=native-qt/real/qt-build/src/core/Release/FIX33
ninja -C native-electron/out -j2 -k 3 obj/third_party/dawn/src/dawn/native/sources/{ProcTable,Device,Surface}.o
python -B -u port/tests/chromium-160/check_objects.py chromium native-chromium/fix33 ProcTable Device Surface
python -B -u port/tests/chromium-160/check_objects.py qt "$out" ProcTable Device Surface
out=native-qt/real/fresh34/src/core/Release/AMD64
for tree in native-chromium/fix33 native-electron/fix34 "$out" native-qt/url-out; do
  ninja -C "$tree" -j1 protoc.exe cppgen_plugin.exe protozero_plugin.exe protozero_descriptor_diff.exe
done
python -B -u port/tests/chromium-160/check_graph.py --prefix "$(cygpath -am /ucrt64)" --v8-config /ucrt64/share/v8-c160/v8-sdk-config.json --chromium native-chromium/fix33 --electron native-electron/fix34 --qt "$out" --qt-probe native-qt/url-out
python -B port/tests/chromium-160/test_shared.py ElectronBuild SourceComparison LinkGraph
bash port/tests/chromium-160/test_transaction.sh
```

```sh
(cd mingw-w64-v8-c160 && V8_BUILD_JOBS=2 MINGW_ARCH=ucrt64 makepkg-mingw -e --noconfirm)
python -B port/tests/v8-chromium/run_sdk.py --slot c160 --prefix "$(cygpath -am /ucrt64)" --out "$(cygpath -am v8-verify)"
(cd mingw-w64-chromium-base-c160 && NINJAFLAGS="-j3 -k 2" MINGW_ARCH=ucrt64 makepkg-mingw -e --noconfirm)
# Revisions 3 through 19
(cd mingw-w64-chromium-base-c160 && NINJAFLAGS="-j2 -k 2" MINGW_ARCH=ucrt64 makepkg-mingw -e --noconfirm)
pacman -Qkk mingw-w64-ucrt-x86_64-{v8-c160,chromium-base-c160}
sha256sum mingw-w64-{v8-c160,chromium-base-c160}/*.zst
```

| UCRT64 package | SHA-256 of local test build |
| --- | --- |
| `v8-c160 16.0.141.27-1` | `b7006e912e37ec83b0b29f3e054cca34b8b43515a2b5ba2d55804726e380f986` |
| `chromium-base-c160 160.0.8195.45-1` | `af0095f8ae26d31bf239ab731273744aaed6a9285dd1c9024d718bf739b92ab8` |
| `chromium-base-c160 160.0.8195.45-2` | `deaa9de4bdbe2580217ee24d9f0f1d3fdb0642445aed4ff1fcc207b9103969bd` |
| `chromium-base-c160 160.0.8195.45-3` | `e13b9192ce791a6812133e061d23f8e5b733f7d697a5f42c14801a3c55b92921` |
| `chromium-base-c160 160.0.8195.45-4` | `5453dd25b6cbf71ac329e0ac52ef5b3223dcc87db966967bf14892500e460720` |
| `chromium-base-c160 160.0.8195.45-5` | `755565b287173d173cb6e6210ddb0e1c09e191d4b83cc215d0637716eb34a9fd` |
| `chromium-base-c160 160.0.8195.45-6` | `f0b13d603946b51f769325ec253495942ae181df75da55fc9f036e758bfb7e00` |
| `chromium-base-c160 160.0.8195.45-7` | `deb937c3fe315070496566026f0d77112e451730ac329344799ee07d843e9df1` |
| `chromium-base-c160 160.0.8195.45-8` | `aa6adaaf5a97f01b93c6a6f999d6bed2b1e7631c585e6e2317e33fc9cffec2e4` |
| `chromium-base-c160 160.0.8195.45-9` | `dfdcff467a112ccfcea1b2221aece9e81c7ebc3d0ec873bd4d90f2c8dd74f422` |
| `chromium-base-c160 160.0.8195.45-10` | `818a85fb6d8119a18447b43f172c7b744b94da870c0bc0d08bf8048f9f2e6c4a` |
| `chromium-base-c160 160.0.8195.45-11` | `99c8c0d323746de7608e66e9a42c9f0904e88149a7b6d0415e4a6c573951d6b1` |
| `chromium-base-c160 160.0.8195.45-12` | `0db2c793307ccf1efca41a0ecd98b6e18aef1892ee271aad27f54cbc854cf61f` |
| `chromium-base-c160 160.0.8195.45-13` | `1614ca3d763353ea3873db7d1cfaf9bb714039134dd0724ad378ce6d915c52e3` |
| `chromium-base-c160 160.0.8195.45-14` | `8cf4689deed483bbe6f16b80073a9d33c32096b1a5be2284703e38defa13f234` |
| `chromium-base-c160 160.0.8195.45-15` | `8973edcd024f578128c340b33a40584b744678048ccea4c202ac5c627628a4f4` |
| `chromium-base-c160 160.0.8195.45-16` | `181ea9669637d5e448c73ce7c182e2740cfd7eea3ff7ac26c9889f19ba403b5f` |
| `chromium-base-c160 160.0.8195.45-17` | `c495229041e0bca276f1431f6f502a3b287e15a567add89ecf13927915c4d132` |
| `chromium-base-c160 160.0.8195.45-18` | `cf049af3f739497455a221a1c73107a1ef385338d7773e677522267f44f8e78c` |
| `chromium-base-c160 160.0.8195.45-19` | `343571851209051f7f45fcd8d0d3d857c87bf8729789e2301c178d671d55adb5` |

### Application inputs

The Qt source check passed 70 checksums. The Electron check generated
435 files including Node's JavaScript sources. Qt generated 232 files
and compiled 40 public API translation units. The response file check
matched 143,069 inputs for WebEngineCore and 4,915 for convert_dict.

```sh
export RUSTC_BOOTSTRAP=1 NODEJS_EXECUTABLE="$(cygpath -am /ucrt64/bin/node.exe)" NINJAFLAGS="-j2 -k 2"
export ELECTRON_V8_EMBEDDER_STRING="-electron.27ffcd7390799f67"
(cd qt-recipe && MINGW_ARCH=ucrt64 makepkg-mingw --verifysource --noconfirm)
python -B port/tests/chromium-160/check_electron.py native-electron/out --js2c
bash port/mingw-w64-qt6-webengine/configure.sh native-qt/qt-cmake native-qt/real
python -B port/mingw-w64-qt6-webengine/response_files.py "$out" --check
python -B -u port/tests/chromium-160/check_graph.py --prefix "$(cygpath -am /ucrt64)" --v8-config /ucrt64/share/v8-c160/v8-sdk-config.json --chromium native-chromium/out --electron native-electron/out --qt "$out" --qt-probe native-qt/url-out
```

The original graphs passed before the ANGLE path change. The revision 7
recheck detected older generator copies in all four output directories,
then stale ANGLE defines in the running Electron and Qt builds. The 16
generator copies differed only in PE metadata. After refreshing them,
the check passed against Chromium, the Qt URL probe and freshly
generated Electron and Qt graphs with the original arguments.

```sh
for app in electron qt; do
    origin=native-electron/out
    target=//electron
    if [[ $app == qt ]]; then
        origin="$out"
        target=//qtcore:QtWebEngineCore
    fi
    graph="native-$app/graph7"
    mkdir -p "$graph"
    cp "$origin/args.gn" "$graph/"
    MSYS2_ARG_CONV_EXCL='*' gn gen "$(cygpath -am "$graph")" --threads=2 \
        --root="$(cygpath -am "native-$app/chromium-160.0.8195.45")" \
        --root-target="$target" --script-executable="$(cygpath -am /ucrt64/bin/python.exe)"
    ninja -C "$graph" -j2 cppgen_plugin.exe protozero_descriptor_diff.exe protozero_plugin.exe protoc.exe
done
python -B -u port/tests/chromium-160/check_graph.py --prefix "$(cygpath -am /ucrt64)" --v8-config /ucrt64/share/v8-c160/v8-sdk-config.json --chromium native-chromium/out --electron native-electron/graph7 --qt native-qt/graph7 --qt-probe native-qt/url-out
```

The Electron build resumed after the compiler fixes and regenerated
its graph. The four checks below passed with SDK revisions 8 through 12, including
the four generator executables in each graph.

```sh
python -B -u port/tests/chromium-160/check_graph.py --prefix "$(cygpath -am /ucrt64)" --v8-config /ucrt64/share/v8-c160/v8-sdk-config.json --chromium native-chromium/out --electron native-electron/out --qt native-qt/graph7 --qt-probe native-qt/url-out
```

On 23 December the graph check passed again against all three active
output directories and the Qt URL probe. The reconfigured Qt response
files matched 143,334 WebEngineCore inputs and 4,915 converter inputs.
The Chromium graph includes the version manifest, the two MEI preload
files and the two isolated web app key distribution files. The Electron
graph includes `resources/default_app.asar`.

The Qt template also listed six files already in Chromium's URL
constants, security interstitial, WebUI and extension targets. Removing
those copies reduced the Windows link from 12,112 to 12,106 direct
objects. All 1,831 archives and 416 library arguments were preserved.
The new Windows and Linux GN graphs each generated 36,481 targets and
the response files matched 143,328 WebEngineCore and 4,915 converter
inputs. All four Windows graphs passed the shared SDK checks again.
An audit of direct and merged C++ sources found only one remaining
repeated source in the Qt dependency tree. Chromium uses `dummy_stub.cc`
in two separate graphics stub DLLs.

The Qt sign-in changes then added four provider objects for the
network tracker, profile metrics and two OAuth features. The Linux and
Windows graphs matched 143,336 WebEngineCore inputs and 4,915 converter
inputs. That build used 12,110 direct objects, 1,831 archives
and 416 library arguments.

The two WebRTC logging schemas generated different files for the same
`chrome.mojom` interfaces. Linking their four MinGW objects with
`ld -r --oformat pe-bigobj-x86-64` reproduced 48 duplicate definitions.
Both graph checks rejected the old inputs. Using the Chromium 160
bindings alone passed the same link with the 287 Qt objects described
below. The Qt recipe now pulls 49 pinned integration files. Its Linux
and Windows graphs match 143,319 WebEngineCore inputs and 4,915 converter
inputs. The Qt link uses 12,108 direct objects, 1,831 archives and 416
library arguments.

The staging test failed when Chromium omitted the five data files and
when the recipes copied locale metadata and generated inspector sources.
After switching to explicit runtime files, the tests passed on Linux
and UCRT64. They cover both static and dynamic ANGLE, language variants,
missing resources and private SDK DLLs. They use small files to exercise
the recipes before the final link.

```sh
python -B port/tests/chromium-160/test_shared.py ApplicationStaging LinkGraph.test_application_resources
python -B -u port/tests/chromium-160/check_graph.py --prefix "$(cygpath -am /ucrt64)" --v8-config /ucrt64/share/v8-c160/v8-sdk-config.json --chromium native-chromium/out --electron native-electron/out --qt "$out" --qt-probe native-qt/url-out
```

The individual compile checks produced 2 Chromium, 6 Electron and 48 Qt
objects. All 56 were x86-64 COFF objects. The checks use GN compiler
invocations and put their outputs outside the ordinary build. The Qt
checks ran in batches as the port progressed. The Qt list now includes
16 more sources covering startup, accessibility, plugin policy, find,
capture and UI integration. The original 48-object count excludes them.

```sh
python -B port/tests/chromium-160/check_objects.py chromium native-chromium/out
python -B port/tests/chromium-160/check_objects.py electron native-electron/out
python -B port/tests/chromium-160/check_objects.py qt "$out"
```

The last focused rebuilds of the browser and print adapters also passed.

```sh
python -B port/tests/chromium-160/check_objects.py qt "$out" content_browser_client_qt
python -B port/tests/chromium-160/check_objects.py qt "$out" print_view_manager_qt print_view_manager_base_qt
```

### Frontend source discovery

The Ninja command check found 4 direct C++ compile edges in
`chrome_initial`, 364 in `electron_lib` and 164 in Qt's `QtWebEngineCore`
target. This includes two generated Electron sources and twelve generated
Qt sources. The following three focused syntax checks passed on UCRT64.

```sh
python -B -u port/tests/chromium-160/check_objects.py qt "$out" --frontend --syntax-only moc_authentication_dialog_controller
python -B -u port/tests/chromium-160/check_objects.py electron native-electron/out --frontend --syntax-only fuses
python -B -u port/tests/chromium-160/check_objects.py chromium native-chromium/out --frontend --syntax-only chrome_exe_main_win
```

In the separate Linux MinGW cross-check, all 364 direct Electron C++
translation units passed with `-fsyntax-only`, including the two generated
sources. The check used GCC 16.2, UCRT64 headers and the Electron GN
definitions and include paths. The count excludes Chromium dependencies
and linker inputs from other targets.

### Changed Chromium C++ sources

The MinGW cross-compiler accepted **4,589 distinct source paths** from
the 159 to 160 update. Of these, 2,299 used Chromium flags and 2,290
used Electron flags. This includes the 301 Windows-specific checks and
the 549 checks described below. The final batch added 3,739 paths.

The selection compared Git blob IDs in the two fork snapshots taken on
22 December. It kept new or changed `.cc` and `.cpp` paths with direct
`cxx` rules that appeared in the inputs of the selected application.
The audit matched each path to its product, compiler exit code zero and
an empty diagnostics log. The input lists came from these commands in
the respective source trees.

```sh
ninja -C out/chromium -t inputs chrome
ninja -C out/electron -t inputs electron
```

These were Linux MinGW GCC 16.2 syntax checks with UCRT64 headers,
GN definitions and include paths. The checks used one product per path
and could fall back to generated headers from the other build. They
exclude files compiled only as members of a jumbo unit, generated
sources and Qt-specific configurations. They do not measure native
object or link completion.

### Chromium jumbo builds

The Windows GN rules contained 107 C++ jumbo units in each application
across six targets. The first MinGW syntax pass reproduced four issues
when the compiler saw the original combined sources.

* The DevTools frame and WebContents maps both used the local helper
  `GetAgentHostInstances`. The WebContents helper now has its own name.
* WebID's email verifier and identity provider both used
  `kBrandingIconsKey`. The verifier now uses a separate identifier and
  still looks up the same JSON field.
* An earlier include introduced `content::features`. The installed-app
  provider now selects the global feature flags explicitly.
* The CSS percentage template was instantiated before its float and
  double specializations. The header now declares both specializations.

After applying the common fixes, **12 of 12** focused Linux MinGW syntax
checks passed using GCC 16.2, UCRT64 headers and the product's GN flags.
Each product contributed four units. All twelve generated include lists
matched the Windows outputs in order and content after normalizing line
endings. The cross-check could use generated headers from a sibling
product for missing inputs.

The Qt layouts exposed more name collisions. Revision 14 qualifies
global `::features` and `::webui::ResourcePath` references in ten
content files. Blink editing now uses `PreviousVisiblePositionOfAlgorithm`
to distinguish the helper in `visible_units.cc` from the one in
`position_units.cc`. Their argument lists were identical.

All 12 focused checks for revision 14 passed. Across both revisions,
the [regression check](README.md#reproduce-the-checks) selected 15 source
paths in each layout. All 26 resulting groups passed the cross-check.
Chromium and Electron had seven groups each. Qt had six in the Windows
working tree and six in the makepkg layout. For example, Blink editing
moved from `core_jumbo_18` to `core_jumbo_16` in the latter.

The wider cross-check passed **428 of 428** combined C++ units across
the six targets. Chromium, Electron and both Qt layouts each contributed
107. It used the Windows GN flags with paths adjusted for the Linux
MinGW compiler, `-O0 -fsyntax-only` and UCRT64 headers. The Qt package
layout used a separate GN generation under the pinned Qt source path.
An audit later found two stale generated headers in both Linux Qt
layouts. They disabled Vulkan in that cross-check. The Windows builds
enabled Vulkan in both headers. The inventory of generated flags for
Chromium and Electron matched the Windows files.
After replacing the stale headers, both Qt layouts passed a new run
with Vulkan enabled in `gpu/vulkan/buildflags.h` and `ui/gl/buildflags.h`.
All 214 checks passed. Each layout contributed 22 content, 6 extensions,
13 net, 3 network service, 51 Blink core and 12 Blink platform units.
These results cover parsing and type checking. They exclude code
generation, linking and application startup.

The Linux MinGW compiler also produced three optimized x86-64 COFF
objects using `-O2 -g0 -c`. The table shows peak resident memory for
each compiler run, measured with GNU time. The Qt row used the package
layout. These sizes matter when running multiple compiler jobs on the
16 GiB Windows build host. The cross-compiled objects were kept out of
the native builds.

| Product | Unit | Source files | Peak KiB |
| --- | --- | ---: | ---: |
| Chromium | `browser_jumbo_14` | 81 | 7,175,488 |
| Electron | `core_jumbo_33` | 94 | 5,352,648 |
| Qt WebEngine | `browser_jumbo_14` | 107 | 8,206,524 |

These smaller UCRT64 checks exercised the whole-unit command in all
three native output directories. Each compiled a seven-file network
unit with `-fsyntax-only`.

```sh
python -B -u port/tests/chromium-160/check_objects.py electron native-electron/out --jumbo --syntax-only net_jumbo_13
python -B -u port/tests/chromium-160/check_objects.py qt "$out" --jumbo --syntax-only net_jumbo_9
python -B -u port/tests/chromium-160/check_objects.py chromium native-chromium/out --jumbo --syntax-only net_jumbo_13
```

### Shared paint code

The full Electron build exposed a GCC error in `cc/paint/paint_op_buffer.cc`.
When the vector grew, libstdc++ tried to copy an entry holding a move-only
image decode lock. Revision 2 of the base package ships the common patch
that makes the entry move-only. These three UCRT64 object builds passed
after applying the same patch to each tree.

```sh
python -B -u port/tests/chromium-160/check_objects.py electron native-electron/out paint_op_buffer
python -B -u port/tests/chromium-160/check_objects.py chromium native-chromium/out paint_op_buffer
python -B -u port/tests/chromium-160/check_objects.py qt "$out" paint_op_buffer
```

### DirectComposition

The Electron build reached a missing `EXPERIMENTAL_IDCompositionDevice7`
declaration in `direct_composition_support.cc`. The MinGW header now
declares the interface using the IID, base and two factory methods from
[Chromium's pinned DirectX headers](https://github.com/microsoft/DirectX-Headers/blob/07b94cba474be6cdfd934febdbd0b21ca0524187/include/experimental-composition/experimental-dcomp.h).
The following UCRT64 checks compiled the affected object under each
product's own flags. The capability check still runs at runtime.

```sh
python -B -u port/tests/chromium-160/check_objects.py chromium native-chromium/out direct_composition_support
python -B -u port/tests/chromium-160/check_objects.py electron native-electron/out direct_composition_support
python -B -u port/tests/chromium-160/check_objects.py qt "$out" direct_composition_support
```

### D3D11On12 device lookup

The full Electron target failed in `D3DImageBacking`. MinGW's
`ID3D11On12Device1::GetD3D12Device` expects an `ID3D12Device**` output,
while `IID_PPV_ARGS` converts the output to `void**`. Passing the interface
ID and the WRL smart pointer separately preserves the required type.
The three isolated object builds passed with the revised common patch.

```sh
python -B -u port/tests/chromium-160/check_objects.py electron native-electron/out d3d_image_backing
python -B -u port/tests/chromium-160/check_objects.py qt "$out" d3d_image_backing
python -B -u port/tests/chromium-160/check_objects.py chromium native-chromium/out d3d_image_backing
```

### System FFmpeg

The installed libavcodec 63.1.102 headers lack `AV_CODEC_ID_AV2`.
The shared code queries the linked FFmpeg library for its AV2 descriptor.
An absent descriptor leaves the codec unsupported. All six object builds
passed. These checks cover compilation only.

```sh
python -B -u port/tests/chromium-160/check_objects.py electron native-electron/out ffmpeg_common ffmpeg_demuxer
python -B -u port/tests/chromium-160/check_objects.py qt "$out" ffmpeg_common ffmpeg_demuxer
python -B -u port/tests/chromium-160/check_objects.py chromium native-chromium/out ffmpeg_common ffmpeg_demuxer
```

The Qt build later failed in `FFmpegGlue::OpenContext` because
`FindDecoder` was missing. Revision 11 uses the same lookup for probing
and decoding in all three products. The lookup accepts only audio decoders
whose exact names appear in Chromium's allowlist. It keeps FFmpeg's own
allowlist check enabled. Streams that need different decoders get no
format-wide override.

All nine objects compiled on Windows. The original Qt Ninja target also
rebuilt successfully. The audio probe used each product's GN flags and
the system FFmpeg DLLs to decode MP3 with `mp3`, Opus with `libopus`,
FLAC with `flac` and AAC with `aac`. Each probe rejected ALAC, a video
codec ID and an unknown ID. Each probe opened a two-track Matroska file
through Chromium's in-memory protocol and verified that FFmpegGlue left
both the MP3 and FLAC tracks free of any format-wide decoder override.
The standalone FLAC sound handler in each product read 1,024 samples
of the 48 kHz mono tone. Each returned a duration of 250 ms and a sample
range of -0.125 to 0.125. Full renderer tests run separately.

```sh
python -B -u port/tests/chromium-160/check_objects.py qt "$out" ffmpeg_glue ffmpeg_common ffmpeg_audio_decoder
python -B -u port/tests/chromium-160/check_objects.py electron native-electron/out ffmpeg_glue ffmpeg_audio_decoder ffmpeg_common
python -B -u port/tests/chromium-160/check_objects.py chromium native-chromium/out ffmpeg_glue ffmpeg_audio_decoder ffmpeg_common
ninja -C "$out" -f qt.ninja -j1 -k 2 obj/media/filters/filters/ffmpeg_glue.o obj/media/filters/filters/ffmpeg_audio_decoder.o obj/media/ffmpeg/ffmpeg/ffmpeg_common.o
python -B -u port/tests/chromium-160/check_audio.py "$out" native-electron/out native-chromium/out
```

### WebNN and LiteRT

The three graphs select the same 1,263 object paths for this check.
Their compiler flags vary. For example, Chromium and Qt define Dawn's
Vulkan validation layer flag and Electron omits it. The comparison
matched the object paths and source paths, including generated files.

| Input directory | C++ objects |
| --- | ---: |
| Dawn, including Tint | 745 |
| LiteRT | 275 |
| ML Drift | 140 |
| WebNN services | 103 |

The MinGW GCC 16.2 syntax check passed for all 1,263 inputs on Linux
using Electron's Windows GN definitions, UCRT64 headers and generated
files. The native Windows check below covers a smaller set. It follows
WebNN's GPU request through LiteRT to the Dawn procedure table.

Revision 16 linked the ML Drift accelerator with Dawn, but the
MinGW patch omitted the call to `dawn::native::GetProcs()` when
`use_dawn=false`. The accelerator needs the procedure table independently
of Chromium's WebGPU setting. The new check rejected the old
`graph_impl_litert.o` even though a partial link already contained the
definition of `GetProcs()`. Revision 17 restores the upstream call
and direct GN dependencies. It leaves the renderer's WebGPU setting
unchanged. Chromium, Electron and Qt each compiled 15 objects on Windows
and passed the caller and partial link checks. Running a WebNN model
with GPU acceleration still requires a functional application.

```sh
out=native-qt/real/fresh34/src/core/Release/AMD64
python -B -u port/tests/chromium-160/check_objects.py electron native-electron/fix34 --webnn-dawn
python -B -u port/tests/chromium-160/check_objects.py chromium native-chromium/fix33 --webnn-dawn
python -B -u port/tests/chromium-160/check_objects.py qt "$out" --webnn-dawn
```

### WebNN and Blink

The Windows Electron compile reproduced GCC's field-order error in
`platform_functions_win.cc`. The updated initializer follows the Windows
`PACKAGE_VERSION` layout and assigns the same values. A separate Linux
cross-compiler pass checked 90 changed Windows source files using MinGW
GCC 16.2.0 and the UCRT64 headers. It selected direct C++ inputs to
Chromium or Electron by path and included the WebNN fix. These were
syntax checks, with one product configuration per file.

The full Electron target then stopped on Blink's ICU version guard.
The installed UCRT64 ICU package was 78.3-4. The upstream ICU
[78.2](https://github.com/unicode-org/icu/blob/release-78.2/icu4c/source/common/ustrcase.cpp)
and [78.3](https://github.com/unicode-org/icu/blob/release-78.3/icu4c/source/common/ustrcase.cpp)
case comparison implementations have the same Git blob ID,
`58b5c5ef6235e5a33c07a8f2fa0f9df2e61d327b`. Blink keeps its
unpaired-surrogate workaround and checks again above 78.3.0.

The full build also exposed a MinGW stream constructor error in Blink's
character data generator. The generator now opens the native wide path
through `std::filesystem::path`. All nine UCRT64 object checks passed.
The three isolated generators linked against `base-c160.dll` and the
installed ICU libraries. All six runs produced identical 197,608-byte
character tables and 122,902-byte line-break headers, covering both
missing and empty `icudtl.dat`.

```sh
for source in platform_functions_win string_impl character_property_data_generator; do
    python -B -u port/tests/chromium-160/check_objects.py electron native-electron/out "$source"
    python -B -u port/tests/chromium-160/check_objects.py qt "$out" "$source"
    python -B -u port/tests/chromium-160/check_objects.py chromium native-chromium/out "$source"
done
bash port/tests/chromium-160/check_character_data.sh native-chromium/out native-electron/out "$out"
```

### Autofill and ICU

All three native builds compiled the country data object and the
Autofill generator. Linked with the installed ICU and base SDK, all
three generated the same 15,738-byte header with 513 country names.
The test also checked the entries for Österreich and 日本. The
SHA-256 was `d831f0a77bb50ebccdf532457c14c2c81446e0cfdf42fed4a448974788142327`.

```sh
bash port/tests/chromium-160/check_country_names.sh native-chromium/out native-electron/out "$out"
```

### Discardable shared memory

GCC 16 rejected `bytes_allocated_(0)` in the shared-memory manager.
The integer overload of `ByteSize` is `consteval`. Its default constructor
already initializes the stored count to zero. Revision 12 uses that
constructor and keeps the existing range checks. The original source
failed in both the Windows Electron build rule and a MinGW cross compile.
All three native compiles and both cross compiles passed with the fix.

```sh
python -B -u port/tests/chromium-160/check_objects.py electron native-electron/out discardable_shared_memory_manager
python -B -u port/tests/chromium-160/check_objects.py qt "$out" discardable_shared_memory_manager
python -B -u port/tests/chromium-160/check_objects.py chromium native-chromium/out discardable_shared_memory_manager
```

### Blink stream validation

A Linux MinGW check of `ValidateAndNormalizeHighWaterMark` failed to find
`isnan`. The cross compiler searched the C include directory before
libstdc++'s `math.h` wrapper. Using UCRT64's header order fixed the check.
The unmodified Chromium file also compiled with all three UCRT64 command
lines on Windows.

```sh
python -B -u port/tests/chromium-160/check_objects.py electron native-electron/out miscellaneous_operations
python -B -u port/tests/chromium-160/check_objects.py qt "$out" miscellaneous_operations
python -B -u port/tests/chromium-160/check_objects.py chromium native-chromium/out miscellaneous_operations
```

### Chromium WebUI resource maps

A separate MinGW pass checked 549 translation units from the Chromium
update and related targets. All 549 passed syntax checks, 332 with
Chromium flags and 217 with Electron flags. The last file needed nine
WebUI headers. GRIT generated the declarations from 253 cache outputs
across 19 manifests. The Windows check also compiled the lookup object
using the native GN command. The full browser build still needs to
generate the bytecode and link the resource definitions.

```sh
python -B -u port/tests/chromium-160/check_webui.py native-chromium/chromium-160.0.8195.45 native-chromium/out
python -B -u port/tests/chromium-160/check_objects.py chromium native-chromium/out --syntax-only chrome_exe_main_win
```

### Chromium split tabs and saved groups

The MinGW check of `browser_commands.cc` failed on an ambiguous
`AddToNewSplit({active_index}, ...)`. GCC considered both the indices
overload and the vector of tab handles. The new initializer-list overload
forwards braced indices to the existing index implementation. The handle
overload and the tab selection logic are unchanged.

The Linux syntax checks passed for the model, the tab list bridge,
browser commands, navigation, context menus, bookmarks, the bookmark
manager API and split-view drag and drop. This brought the total to 301
distinct files in the Windows-specific cross-compiler pass. Of these,
184 used Electron flags and 117 used Chromium flags. The total includes
the 90 files described above. On Windows the following command compiled
both affected Chromium objects. Running the tab UI remains open.

```sh
python -B -u port/tests/chromium-160/check_objects.py chromium native-chromium/out browser_commands tab_strip_model
```

The saved-group listener and two tab-strip controllers reproduced the
same overload ambiguity in `AddToExistingGroup` and `RemoveFromGroup`.
Revision 10 routes braced indices to the existing index overloads for
both operations. All five callers using braced indices and the eight
split-tab files passed the MinGW syntax check. The following Windows
build compiled all five objects, including both saved-group sources.

```sh
python -B -u port/tests/chromium-160/check_objects.py chromium native-chromium/out local_tab_group_listener tab_strip_model tab_strip_collection_controller browser_tab_strip_controller tab_group_sync_delegate_desktop
```

### Windows sandbox

Five allocation sites in the MinGW patch used ordinary array allocation
with Chromium's NT deallocators. Revision 6 pairs each allocation with
its corresponding deallocator. The Electron launcher no longer forces
`--no-sandbox`. The updated launcher compiled and the clean source replay
confirmed that the override was absent.

```sh
python -B -u port/tests/chromium-160/check_objects.py electron native-electron/out electron_main_win
```

A standalone broker linked against the Chromium 160 sandbox objects
started a child on the unelevated Windows 11 desktop. The child verified
its restricted token, untrusted integrity level and job membership, then
exited with status zero. An elevated SSH session gave child status
`0xc0000142` during DLL initialization. Neither result establishes
whether a browser renderer starts with its full policy.

With AppContainer enabled, the child initially exited with `0xc0000135`
when the SDK DLLs were inaccessible. The staged test with 44 runtime files
passed both configurations. The child verified the AppContainer token
and the system call restriction in the second configuration.

The repeat test from MSYS2 exposed another cause of `0xc0000135`.
With the same files, permissions and search path, the child passed with
`Path` and failed with `PATH`. The broker dropped the uppercase spelling
when filtering the environment. Matching the allowed names without
regard to ASCII case fixed the MSYS2 launch. On the non-elevated Windows
desktop the restricted child and AppContainer child both exited zero.
The AppContainer child checked that `Path` survived, the extra
`PATH_SANDBOX_TEST` variable was absent and Win32k lockdown was active.

The SDK package check rejected a linked resource, preserved unrelated
files and verified the permissions on executable and data files. A second
pass updated zero files. The separate pacman test installed and upgraded
a small package with the same Chromium hook. Both transactions set the
two capability entries on the executable.

```sh
bash port/tests/chromium-160/test_transaction.sh
NINJAFLAGS="-j1 -k 2" bash port/tests/chromium-160/sandbox-probe/run.sh native-chromium/chromium-160.0.8195.45 native-chromium/sbox-out
```

### Electron startup and graphics

Windows compiled and linked the 12 startup objects in a separate GN
directory. The check covers the Win32 entry point, command line, Node
mode fuse, browser delegate, Node service and Windows event loop. It
checks the calls out to Chromium and Node without starting an application.

The wider test used MinGW GCC 16.2 on Linux with the Windows GN flags,
headers and generated sources. The frontend and launcher alone left
references to the IPC bindings and `SerializedValue`. Adding the 18
shell objects resolved those references. With the Chromium UI and
spellcheck objects included, the complete selection had 490 C++ objects.

| Electron target group | Objects |
| --- | ---: |
| Windows launcher | 1 |
| Electron library | 364 |
| Shell, extension registries and IPC | 18 |
| Chromium sources selected by Electron | 107 |

Both hosts ran `ld -r` on this same set of cross-compiled objects. The
test matched the exact COFF names before demangling. No references in
`electron::`, `gin_helper::`, `asar::` or `node::mojom::` remained unresolved.
All 297 V8 references matched the c160 import libraries, including 291
DLL imports and six serializer and deserializer functions. The test
excludes the resource object and leaves external libraries such as Node
and Chromium content for the final executable link.

```sh
python -B -u port/tests/chromium-160/check_objects.py electron native-electron/gen27 --electron-startup
python -B -u port/tests/chromium-160/check_electron.py native-electron/gen27 --link-frontend --objects link27/inputs27 --prefix "$(cygpath -am /ucrt64)"
python -B port/tests/chromium-160/test_shared.py ElectronBuild
```

The shared V8 build embeds its startup data. With external startup data
disabled, GN skips the snapshot checksum header. Electron checks that
header only for builds that can load a separate snapshot. The following
UCRT64 build passed for both the JavaScript environment and the menu
source that includes the Win32 mouse hook state.

```sh
python -B -u port/tests/chromium-160/check_objects.py electron native-electron/out javascript_environment electron_api_menu_views
```

In the static ANGLE configuration, Chromium emits dummy EGL and GLES
DLLs. The staging test initially found both in Electron's package.
After the recipe change, `python3 -B tests/chromium-160/test_shared.py ApplicationStaging`
passed for both applications with static and dynamic ANGLE.

Windows also compiled the accessibility page and Win32 window hooks.
Electron now guards the Windows platform node counters with Chromium's
`HAS_NATIVE_ACCESSIBILITY` flag. The shared build disables the native
accessibility backend. The window hooks use Chromium's `windowsx_shim.h`
to keep Win32 macros from expanding C++ method names.

```sh
python -B -u port/tests/chromium-160/check_objects.py electron native-electron/out accessibility_ui native_window_views_win
ninja -C native-electron/out -j2 -k 2 obj/cc/paint/paint/paint_op_buffer.o
```

### Electron picture-in-picture

The Electron patch for automatic picture-in-picture omits Chrome's
permission overlay in unbranded builds. GCC 16.2 rejected the remaining
`GetOverlayView` implementation because destroying its returned
`std::unique_ptr` required the complete `AutoPipSettingOverlayView` type.
The Electron recipe now uses the caller's branding guard for both the
declaration and definition. The clean source replay matched both files
in the tested tree. The manager and the video overlay compiled on Windows.

```sh
python -B -u port/tests/chromium-160/check_objects.py electron native-electron/out picture_in_picture_window_manager video_overlay_window_views
```

### Electron MSIX and certificate viewer

The two additional Electron objects below compiled with UCRT64. The
standalone probe ran on Windows 11 against an installed Calculator package.
It queried PackageManager interfaces 5 and 9, toggled five settings on
a local AddPackageOptions object, read package signature and installer
information through IPackage4 and IPackage6, and checked the lifetime
and single delivery of the completion callback. Calculator returned a
Store signature and no App Installer metadata. No deployment was started.

```sh
python -B port/tests/chromium-160/check_objects.py electron native-electron/out electron_api_msix_updater certificate_viewer_win
source_dir=native-electron/chromium-160.0.8195.45/electron
g++ -std=c++20 -Wall -Wextra -Werror -fno-exceptions -municode -I"$source_dir" port/mingw-w64-electron/msix-probe.cc -lruntimeobject -lole32 -luuid -o msix-probe.exe
package=$(powershell.exe -NoProfile -NonInteractive -Command 'Get-AppxPackage Microsoft.WindowsCalculator | Select-Object -First 1 -ExpandProperty PackageFullName' | tr -d '\r')
./msix-probe.exe ${package:+"$package"}
```

Omitting the argument skips only the installed package queries.

### Native links and runtime tests

The following builds and isolated tests passed. The base smoke test ran
the thread pool, Mojo pipe, JSON and ICU checks. Qt tested custom URL
registration, origin handling, serialization and WebChannel messages
over Mojo. A subsequent Windows run built the Qt message pump with the
installed `base-c160.dll` and `Qt6Core.dll`. Immediate and delayed tasks,
nested work, posting from a worker thread and shutdown passed.
Chromium's early browser host verified the profile and
the loaded base, allocator and Abseil modules. Electron's real patched
libnode reported Node 26.15.0, ABI 154 and V8
`16.0.141.27-electron.27ffcd7390799f67`. It verified the installed V8
DLLs, WebAssembly validation, a second JS context and the event loop.
The rebuilt Node host loaded a MinGW Node-API 8 module using imports
from `electron_node_probe.exe`. The module found `libv8-c160.dll`,
returned 42 for 21 and raised a TypeError for a string. The staged
`electron.exe` still needs to pass its own copy of this test.

```sh
ninja -C native-chromium/out -j1 -k 2 chrome_elf.dll
ninja -C native-chromium/out -j1 -k 2 chrome_wer.dll
ninja -C native-chromium/out -j2 -k 2 chrome_proxy.exe chrome_pwa_launcher.exe
cp port/mingw-w64-electron/addon.c native-electron/
ninja -C native-electron/out -j1 -k 2 electron_node_probe
for f in mingw-w64-chromium-base-c160/src/out/smoke.exe native-qt/{url-out/qt_url_probe,mojo-out/qt_mojo_probe}.exe; do
    bash port/mingw-w64-qt6-webengine/run-installed.sh "$f"
done
bash port/tests/chromium-160/check_elf.sh native-chromium/chromium-160.0.8195.45 native-chromium/out
python -B port/mingw-w64-qt6-webengine/check_pump.py native-qt/qt-cmake "$out"
(source port/mingw-w64-electron/PKGBUILD
 srcdir="$PWD/native-electron"
 _test_embedding)
```

### Chromium launcher

On Windows 11 the UCRT64 launcher linked in a separate build directory
while the browser DLLs were compiling. The isolated Ninja graph used
the GN launcher rules and all 417 direct inputs (278 objects and 139
archives). It reused 385 existing inputs and built the rest with 94 C++
compilations, two resource compilations and 12 archive steps. It retained
the Rust libraries and `chrome_elf.dll`, omitting `chrome.dll` from the
link command. The executable loads the browser DLL at runtime. The full
package graph still builds both browser and renderer DLLs.

```sh
ninja -C native-chromium/launch29 -j1 -k 3 chrome.exe
bash port/tests/chromium-160/check_elf.sh native-chromium/chromium-160.0.8195.45 native-chromium/out native-chromium/launch29/chrome.exe
```

The early host and all six launcher cases passed. With a normal build,
pass `native-chromium/out/chrome.exe` as the last argument. The launcher
test uses two temporary DLLs with different exports and verifies the
paths of its seven shared SDK dependencies. Codes 40, 41 and 51 identify
the test entry points. Code 7 is Chromium's missing-data result.

| Process | Files present | Result |
| --- | --- | --- |
| Browser | Neither engine DLL | 7 |
| Browser | Browser DLL | ChromeMain, 40 |
| Renderer | Browser DLL | ChromeMain, 41 |
| Renderer with `--separate-renderer-binary` | Browser DLL | 7 |
| Renderer with `--separate-renderer-binary` | Both DLLs | ChromeRendererMain, 51 |
| Renderer | Both DLLs | ChromeMain, 41 |

These runs stop at the entry point. They do not exercise page rendering
or a broker-launched renderer.

### Separate renderer link

The MinGW shared library rule passes the direct inputs to
`ld --whole-archive`. The renderer linked `chrome_content_client.o`
directly and also picked it up from `obj/chrome/common/libcommon_lib.a`.
Both Windows objects had the same SHA-256 despite the renderer define.
A partial link of the two objects reproduced 22 duplicate definitions
on UCRT64 and with the Linux MinGW cross-compiler. Linking the archive
alone produced all 22 `ChromeContentClient` definitions on both hosts.

Revision 19 removes the direct source from the MinGW renderer target.
The browser and renderer each link the archive once. The graph check
rejected the original renderer and accepted the corrected link.
The renderer now has 12,209 direct link inputs, down from 12,210.
The Chromium browser and Electron application rules were byte-identical
to their revision 18 versions on each host. Qt reordered generated moc
inputs. All its input paths remained the same.
The full DLL link and both live renderer modes remain open.

The startup check uses the two separate delegate builds and the two
objects from `common_lib`. Without the constants object the first
partial link left `ChromeContentClient::kPDFInternalPluginPath`
unresolved. With both objects, the five-object browser link and
six-object renderer link passed on Linux MinGW and Windows using the
same nine cross-compiled objects. Both defined `DllMain`, their
respective `ChromeMain` or `ChromeRendererMain` entry point and the
expected delegate and client methods. The call to `content::ContentMain`
still depends on the full application link. A second run compiled all
nine objects with UCRT64 GCC on Windows. The five-object browser link
and six-object renderer link both passed again.

```sh
python3 -B tests/chromium-160/test_shared.py LinkGraph.test_chrome_content_client_in_whole_archive
python3 -B tests/chromium-160/test_shared.py LinkGraph.test_chromium_dll_startup
python -B -u port/tests/chromium-160/check_objects.py chromium native-chromium/fix33 chrome_content_client
python -B -u port/tests/chromium-160/check_objects.py chromium native-chromium/fix33 --chromium-startup
```

The same audit found seven repeated source paths among Electron's
objects and archive members. Its executable link uses `--start-group`,
which lets the linker select individual members. A focused check
compiled each path twice with its two Windows GN configurations and
the Linux MinGW compiler. For the one jumbo member it compiled the source
separately with the unit's flags. All seven pairs of objects matched
byte for byte. On both hosts, a grouped partial link of those inputs
yielded the same 343 public symbols as one copy of each. Forcing all
archive members into that test produced 217 duplicate definitions.
This test leaves the rest of the Electron executable out of the link.

### Vulkan and SwiftShader

The original Qt ANGLE objects looked for the driver manifest two
directories above `bin`. The probe rejected that path before loading
Vulkan. The fixed Qt graph resolves the manifest from one level above
`bin`. Chromium and Electron still use two levels from `lib/<app>`.
The generated path checks passed in all three Linux graphs and the
three focused Windows graphs.

Each Windows test used an isolated `vk-out` with the corresponding
product's `args.gn`. The normal desktop runs all created a Vulkan
instance and verified the identities of the staged loader and SwiftShader
DLLs. In the elevated SSH session the same checks found the manifest
and loaded the correct loader, but Vulkan searched the registry for
drivers and instance creation failed. The tests cover the ANGLE loader
objects. The full products still need GPU process tests.

```sh
# Run in a non-elevated UCRT64 shell after exporting the build variables above.
for app in qt electron chromium; do
    src="native-$app/chromium-160.0.8195.45"
    vk="native-$app/vk-out"
    args="native-$app/out/args.gn"
    if [[ $app == qt ]]; then args="$out/args.gn"; fi
    mkdir -p "$vk"
    cp "$args" "$vk/args.gn"
    MSYS2_ARG_CONV_EXCL='*' gn gen "$vk" --threads=2 --root="$src" \
        --root-target=//third_party/angle/src/common/vulkan:angle_vulkan_icd \
        --script-executable="$(cygpath -am /ucrt64/bin/python.exe)"
    python -B port/tests/chromium-160/check_angle.py "$app" "$vk"
done
```

### Linux controls

Run these at the repository root with clean inputs and a new output
directory for each replay. Both replays passed. The Electron replay
applied 201 upstream patches plus the MinGW changes. The Qt replay
applied the shared MinGW port, Qt adapters and system dependency
substitutions. All 131 files touched by the frontend, Chromium core and
cookie patches matched their counterparts on the Windows build host by
SHA-256. The 34 shared integration tests and seven response file tests
passed. The SwiftShader packaging fixture passed on both Linux and
UCRT64. It exercises both layouts of the application recipes and checks
the installed c160 sandbox hooks and launchers. The Linux cookie control passed six loopback requests
covering allow, deny, policy disconnect and filter removal. It uses
the top-frame origin or representative site URL for the first party.
Full-path behavior needs testing against a live Qt profile.

```sh
python3 -B tests/chromium-160/test_shared.py
python3 -B tests/v8-chromium/test_swiftshader.py
python3 -B mingw-w64-qt6-webengine/test_response.py
bash tests/chromium-160/replay.sh "$SRCDEST" "$electron_work"
bash mingw-w64-qt6-webengine/replay.sh "$SRCDEST" "$qt_work"
python3 -B mingw-w64-qt6-webengine/check.py --qt "$QT_SRC" --chromium "$CHROMIUM_SRC"
# Use a separate tree prepared with the Qt Linux control patches.
OUT_DIR="$QT_LINUX_TREE/out/qt" JOBS=5 bash mingw-w64-qt6-webengine/cookie-probe/run.sh "$QT_LINUX_TREE"
python3 -B mingw-w64-qt6-webengine/cookie-probe/run.py "$QT_LINUX_TREE/out/qt/qt_cookie_probe"
```

### Qt Windows factory symbols

The original Qt override object collided with Chromium's definitions
of `CreateWebContentsView`, `GetFontList_SlowBlocking` and
`OSExchangeDataProviderFactory::CreateProvider`. Its two-argument
`CreateVulkanImplementation` also went unused because Chromium 160
calls the three-argument function.

The corrected Windows objects passed the symbol checks and the
relocatable link. Qt owns the view and Vulkan factories. Chromium
supplies the Windows font list and drag data provider. The Qt object
references both Vulkan backends. Runtime selection still needs a GPU
process test.

```sh
out=native-qt/real/qt-build/src/core/Release/AMD64
python -B -u port/tests/chromium-160/check_objects.py qt "$out" --qt-factories
```

The Linux MinGW check used the full `browser_jumbo_18` object in place
of the individual Aura source and the refreshed Windows Vulkan headers.
The same `ld -r --oformat pe-bigobj-x86-64` command reported the three
duplicate definitions before the patch and passed after it. The
unoptimized browser object contained 54,157 sections. A second link
using the optimized browser and Qt override objects also passed.
A clean source replay reproduced the three patched files exactly.

### Qt profile and WebRTC services

The first MinGW compile failed in `chrome_signin_client`,
`force_signin_verifier`, `webrtc_event_log_manager_common` and
`webrtc_logging_controller`. The Qt profile lacks Chrome's desktop
profile manager and enterprise policy APIs. System zlib also declares
`next_in` as mutable. The initial partial link test exposed a reference
to `g_browser_process` in the network callback helper's metrics timer.
Qt now keeps network connection observation and omits the timer.

The native UCRT64 and cross MinGW service checks both passed with all
12 objects. A clean replay reproduced all 12 changed source files.
GCC 16.2 compiled
all 83 additional sources in the six Qt support targets and Chromium's
browser actuator feature target using the Windows GN flags and headers.
An `ld -r --oformat pe-bigobj-x86-64` link of those 83 objects, 164
private Qt objects and 40 public API objects passed. This checks for
duplicate definitions. The full DLL link and runtime behavior remain
open, including services referenced by push messaging.

```sh
python -B -u port/tests/chromium-160/check_objects.py qt "$out" --qt-services
```

The extended service check also covers the event log uploader, text
log uploader and text log handler. The Qt configuration rejects upload
requests before dereferencing Chrome's browser process or its absent
uploader. The 15-object check passed with the MinGW cross-compiler
and on Windows UCRT64.

### Qt printing

The original Windows print objects referenced five missing Chrome
providers, including `g_browser_process`, `PrinterQueryOop` and the
PDF-to-EMF converter. Qt also passed a null job manager to Chromium,
which dereferences it when a job starts. Qt now passes its existing
manager and uses its own print locale and whole-document path.
The seven-object test passed on Windows UCRT64 and in the MinGW
cross-build. The updated 289-object partial link passed with the two
Chromium WebRTC binding objects. Printing through the candidate DLL
still needs runtime verification.

```sh
python -B -u port/tests/chromium-160/check_objects.py qt "$out" --qt-printing
```

### Qt DevTools

The original inspector objects referenced Chrome's global browser
process, window collection, themes, sign-in UI, file dialogs and
other desktop services. They failed the new symbol check. The updated
Qt binding passed the 18-object partial link on Windows UCRT64 and with
the Linux MinGW cross-compiler. The 289-object cross-link also passed.
A clean replay reproduced all six DevTools files.

```sh
python -B -u port/tests/chromium-160/check_objects.py qt "$out" --qt-devtools
bash port/mingw-w64-qt6-webengine/check_profile.sh --compile native-qt/real/qt-build
xvfb-run -a bash mingw-w64-qt6-webengine/check_profile.sh --control "$scratch"
bash port/mingw-w64-qt6-webengine/check_profile.sh --control "$PWD/control-qt20"
```

The expanded profile test compiled with the generated Windows headers.
The installed controls passed all nine Qt Test entries, including a
DevTools preference request on two consecutive attachments. The c160
service callbacks, save and cancel checks require the finished DLL.

### Qt accessibility

The original partial link failed with eight duplicate factory
definitions. Chromium compiled fallback implementations because the
native Chrome accessibility backend was off, while Qt supplied its own
nodes, managers and formatters. Qt now owns the eight factories and
Chromium keeps the two common formatter entry points. The accessibility
page and spellchecker no longer reference Chrome's browser window list,
window metadata or regular-user helper.

```sh
python -B -u port/tests/chromium-160/check_objects.py qt "$out" --qt-accessibility
```

All 12 objects compiled and linked together on Windows UCRT64 and with
the Linux MinGW cross-compiler. The combined 295-object cross-link passed.
This tests symbol ownership. Inspecting page trees with a running Qt
application still requires the completed DLL.

### Qt extension registries

The original Qt build generated 438 Chrome functions plus three Qt
functions. Only 14 Chrome implementations were present. The old graph
also brought in desktop AI, search and theme objects. The new Qt graph
has 14 direct `chrome/browser` objects in its response file, down from
298. It keeps both API providers and all 17 implemented functions.

The Qt tabs source initially included the removed `base/containers/contains.h`.
The clean Windows compile then exposed a dependency on Chrome's generated
`tabs.h` through the WebRTC extension. An older cross-compiled object
also referenced `extensions::ExtensionTabUtil::GetTabById`. The updated
check rejects that reference and tests each generated registration.

```sh
python3 -B tests/chromium-160/test_shared.py
python3 -B mingw-w64-qt6-webengine/test_response.py
bash mingw-w64-qt6-webengine/replay.sh "$sources" "$work"
```

In the Windows UCRT64 checkout, `out` points to the regenerated GN
directory. A fresh standalone graph needs the four SDK generator copies
before the shared input check.

```sh
(cd qt-recipe && MINGW_ARCH=ucrt64 makepkg-mingw --verifysource --holdver --noconfirm)
python -B -u port/mingw-w64-qt6-webengine/response_files.py "$out" --check
python -B -u port/mingw-w64-qt6-webengine/check_generated.py "$out"
ninja -C "$out" -j1 cppgen_plugin.exe protoc.exe protozero_descriptor_diff.exe protozero_plugin.exe
python -B -u port/tests/chromium-160/check_graph.py --prefix "$(cygpath -am /ucrt64)" --v8-config /ucrt64/share/v8-c160/v8-sdk-config.json --chromium native-chromium/out --electron native-electron/out --qt "$out" --qt-probe native-qt/url-out
python -B -u port/tests/chromium-160/check_objects.py qt "$out" --qt-extensions
```

The response files matched 138,751 WebEngineCore inputs and 4,915
dictionary inputs on Windows and Linux. The Windows graph generated
223 files. The SDK check found no mismatches in 5,652 sources and
1,552 generated files. All four graphs passed with 150 V8 settings and
44 shared imports each. All 16 Windows extension test objects compiled
and linked together. The MinGW cross-link passed with 317 objects.
Extension invocation in a running Qt process still requires the DLL.

### Qt push messaging

The original partial link required five unavailable Chrome symbols.
Three belonged to the site engagement budget, one to browser window
enumeration and one to Chrome's notification service. Qt now uses the
profile's own notification service and checks visible web contents in
that profile. The revised 22-object MinGW link supplied all 15 checked
definitions and dropped the desktop dependencies. The wider link passed
with 324 objects, including 40 previously linked public API objects.
The clean replay reproduced all 12 Chromium and five Qt changes.

The previous WebEngineCore link command failed the new check for
`dpapi_key_provider.o`. The updated GN graph contains one copy. Both
Windows and Linux response files matched 138,753 WebEngineCore inputs
and 4,915 dictionary converter inputs. Windows generated 223 files.
The graph check used fresh Chromium and Qt output directories while
the application builds continued in their original directories.
All four graphs passed with 150 V8 settings and 44 shared imports.
The installed SDK matched 5,652 source and 1,552 generated inputs.
All 22 native Windows objects compiled and passed the partial link.

```sh
out=native-qt/real/qt-build/src/core/Release/FIX23
python -B -u port/mingw-w64-qt6-webengine/response_files.py "$out" --check
python -B -u port/mingw-w64-qt6-webengine/check_generated.py "$out"
python -B -u port/tests/chromium-160/check_graph.py --prefix "$(cygpath -am /ucrt64)" --v8-config /ucrt64/share/v8-c160/v8-sdk-config.json --chromium native-chromium/fix24 --electron native-electron/out --qt "$out" --qt-probe native-qt/url-out
python -B -u port/tests/chromium-160/check_objects.py qt "$out" --qt-push
```

### Qt Windows spellcheck

The first 324-object link left three `SpellingRequest` symbols unresolved.
Qt selected the implementation only on macOS. Chromium 160 also uses the
class on Windows. The corrected graph checks both feature flags and puts
the request handler on the DLL link command. The new assertion rejected
the previous graph. The 325-object MinGW cross-link resolved all three
symbols. The native Windows check compiled and linked all seven spelling
objects. The two response files matched 138,755 and 4,915 inputs on
both hosts. All four Windows graphs and the clean source replay passed.

```sh
python -B -u port/tests/chromium-160/check_objects.py qt "$out" --qt-spellcheck
python3 -B tests/chromium-160/test_shared.py
```

### Qt WebRTC capture and DevTools

The 325-object MinGW check exposed four unresolved symbols in the
DevTools dispatcher, WebRTC log and desktop source list. The Qt build
now links Chromium's visual logging implementation. WebRTC reports the
audio sandbox feature that the Qt embedder uses. The window protection
check uses the native window handle and rejects failed affinity queries.

The new 327-object partial link passed the capture, DevTools, spelling,
push, printing, accessibility, extensions and services checks. Windows
compiled and partially linked the five capture and 19 inspector objects.
The new Qt graph matched 138,759 core inputs and 4,915 dictionary inputs
on both hosts. The four consumer graphs passed and the clean replay
matched the edited sources.

```sh
out=native-qt/real/qt-build/src/core/Release/FIX23
python -B -u port/tests/chromium-160/check_objects.py qt "$out" --qt-capture
python -B -u port/tests/chromium-160/check_objects.py qt "$out" --qt-devtools
python -B port/mingw-w64-qt6-webengine/check_capture.py "$out" --compile-only
# On the Windows 11 desktop
"$out/private-check/check_capture.exe"
```

The desktop test passed eight cases. It changed a real window's affinity
from unrestricted to monitor only, excluded it from capture and restored
it. It checked a destroyed handle, a null handle, a picker session and a
screen. This test exercises the policy without opening a capture stream.

### Qt frontend coverage

The MinGW cross-compiler accepted all 164 C++ translation units in the
updated `obj/qtcore/QtWebEngineCore.ninja` target with `-fsyntax-only`,
the Windows include files and the GN flags for each source. This includes
the profile adapter, favicon and autofill code, media controls and the
WebContents adapter. The Windows graph selects Chromium's clipboard and
enables Vulkan for the compositor. The clean source replay matched all
132 Qt and 61 Chromium files compared with the checked trees.

After synchronizing the generated Vulkan headers with Windows, GCC
16.2 compiled all 164 private sources as optimized MinGW COFF objects.
The relocatable link passed for those objects alone and together
with the 40 Windows public API objects. The check excludes the rest of
Chromium and cannot verify the final DLL's external references.

On the regenerated Win32 graph, the SDK input gate reported zero
mismatches, 235 generated files passed verification and all 40 public
WebEngineCore API objects compiled. Separate MinGW syntax checks passed
for Chromium's cookie store, URL request job, cookie manager, network
service initialization, compositor transport factory and Blink LocalFrame.

The staging test first reproduced an extra `msys64` directory under the
package root. After passing the UCRT64 prefix explicitly at install time,
`bash mingw-w64-qt6-webengine/test_staging.sh` passed on Linux
and Windows. The test uses CMake and the actual package function with
small stand-ins for the DLL, helper and dictionary tool. It also rejected
a staged `Qt6WebEngineCore.debug`. The installed QtCore enabled separate
debug files by default. Disabling them in the MinGW integration removed
all nine debug file installs from the generated scripts.

```sh
python3 -B mingw-w64-qt6-webengine/test_response.py
bash mingw-w64-qt6-webengine/replay.sh "$cache" "$work"
```

### Qt application checks

Compiling the new profile test as a DLL consumer exposed an invalid
`dllimport` on the inline `QWebEngineFrame::printToPdf(std::nullptr_t)`
overload. Removing the annotation allowed the consumer to compile with
the new headers. The two affected DLL objects compiled again. A clean
Windows CMake configuration excluded the separate Qt PDF and driver
targets, kept WebEngine printing enabled and passed a 210-step dry run.

```sh
python -B port/mingw-w64-qt6-webengine/check_api.py native-qt/real/qt-build qwebengineframe qwebenginepage
ninja -n -C native-qt/verify/qt-build -j1
bash port/mingw-w64-qt6-webengine/check_profile.sh --compile native-qt/verify/qt-build
```

Before adding the inspector test, both controls passed eight entries including
the shared AV1 encode/decode fixture. The Linux
control used Chromium 140.0.7339.264. The non-elevated Windows 11 control
used Chromium 140.0.7339.225 and logged GPU context warnings with GPU
acceleration disabled. Linking and running this test against the new
WebEngine DLLs remains open.

After adding the inspector and push tests, the Linux control passed
all ten entries. On Windows, four page loads timed out under concurrent
compilation. The hidden renderer ran at idle priority even when the
test process ran at normal priority. With `--disable-renderer-backgrounding`
in the test harness, the same executable passed all ten entries in
19.3 seconds. A clean rebuild and rerun passed in 22.5 seconds. The
test compiled against the new Qt headers in both Windows build trees.
It checks profile isolation and a local worker's empty subscription
twice. Delivery from a push server remains untested.

```sh
xvfb-run -a bash mingw-w64-qt6-webengine/check_profile.sh --control "$scratch"
bash port/mingw-w64-qt6-webengine/check_profile.sh --control "$PWD/control-final23"
bash port/mingw-w64-qt6-webengine/check_profile.sh --compile native-qt/real/qt-build
```

### Qt tools and plugins

All 62 additional C++ objects compiled with the UCRT64 CMake rules.
The count includes three process objects, seven Widgets objects, 23 Quick
objects, 27 QML and Designer objects and two dictionary tool objects.
These checks ran separately from the active WebEngineCore build.

The converter initially failed on missing Crubit headers and Hunspell's
new buffer parameter. With the same C++23 settings and include paths as
WebEngineCore and a writable span for the output, it compiled and linked.
The isolated link used the generated Windows resource and CMake link
commands, the build's GN response files and 18 separately compiled
Hunspell and converter objects. The executable imported `base-c160.dll`
and `base_i18n-c160.dll` and passed the UTF-8 and suffix rule test.
Removing the unnecessary WebEngineCore dependency reduced the converter
dry run from 72 steps to 14. The other Qt DLLs still need to link.

```sh
ninja -C native-qt/verify/qt-build -n -j1 qwebengine_convert_dict
(source port/mingw-w64-qt6-webengine/PKGBUILD
 _test_dictionary native-qt/verify/qt-build/share/qt6/bin/qwebengine_convert_dict.exe)
```

### PDFium and Little CMS

The original browser, renderer, Electron and Qt link commands all had
`-llcms2` and 26 bundled Little CMS objects. PDFium's `fxcodec` selected
the system ICC header privately. The page code including its public
header selected the bundled copy. The new checks rejected all four links
and all three sets of page compiler flags.

The revision 18 patch makes `third_party:lcms2` a public dependency of
`fxcodec`. That group already selects the implementation from the GN
setting. With `use_system_lcms2=true`, both sets of compiler flags now
include `USE_SYSTEM_LCMS2`. Each product dropped exactly 26 C files from
the native inventory. Every remaining input kept its revision 17 hash.
A separate Linux MinGW cross-check passed all 1,147 C++ syntax
checks in Electron's PDF targets. These comprised 1,067 PDFium inputs
and 80 Chromium PDF inputs. The first run lacked a generated Mojo
message ID header. Running its GN generator on Windows and copying
the header to the test tree resolved the remaining failure. The
cross-compiler also emitted a COFF object for PDFium's one C source,
`jpeg_common.c`.

On Windows, all five objects compiled in each of the three configurations.
The updated Qt response files matched 138,707 WebEngineCore inputs and
4,915 dictionary converter inputs on Linux and Windows. The core link
lists 11,404 objects, 1,746 archives and 416 library arguments.

The three native ICC runs used PDFium's actual transform and allocator
objects with each product's GN flags. Each rejected a malformed profile,
preserved the floating-point sRGB pixel and converted two RGB pixels to
a BGR scanline. Each executable imported `liblcms2-2.dll` and the
shared c160 PartitionAlloc library.

```sh
export RUSTC_BOOTSTRAP=1 NODEJS_EXECUTABLE="$(cygpath -am /ucrt64/bin/node.exe)" NINJAFLAGS="-j1 -k 2"
export ELECTRON_V8_EMBEDDER_STRING="-electron.27ffcd7390799f67"
out=native-qt/real/fresh34/src/core/Release/AMD64
python -B -u port/tests/chromium-160/check_objects.py electron native-electron/fix34 icc_transform cpdf_colorspace cpdf_dib cpdf_docpagedata cpdf_iccprofile
python -B -u port/tests/chromium-160/check_objects.py qt "$out" icc_transform cpdf_colorspace cpdf_dib cpdf_docpagedata cpdf_iccprofile
python -B -u port/tests/chromium-160/check_objects.py chromium native-chromium/fix33 icc_transform cpdf_colorspace cpdf_dib cpdf_docpagedata cpdf_iccprofile
```

### Media library resolution

The first media probes used Chromium's MinGW linker wrapper for all
four links. That masked a Qt error. CMake calls g++ directly and the
exported response file contained 21 flags like `-ld3d11.lib`. A direct
UCRT64 link failed on all 21 names. The exporter now strips the MSVC
suffix from `-l` arguments before writing the file. The corrected file
retained all 416 arguments and matched the copy that CMake passes to g++.

The four UCRT64 probes passed again using the MinGW wrapper for Chromium
and Electron and the Qt response file for the direct g++ link. The Qt
probe checks the 274 external library arguments and leaves out the 142
local Rust archives that are generated as the application builds.
All eight DLLs in each process matched the installed files for avcodec,
avformat, avutil, libaom, dav1d, Opus, FLAC and Little CMS. The probes check the
library search path and call each library. They omit the application
objects, so unresolved references in those objects remain possible.

| Link rule | Library arguments | Matching DLLs |
| --- | ---: | ---: |
| Chromium browser | 280 | 8 |
| Chromium renderer | 265 | 8 |
| Electron | 277 | 8 |
| Qt WebEngineCore | 274 | 8 |

The repeat with revision 18 used fresh GN directories. The Qt response
file check needs the Rust system libraries staged in that directory.

```sh
out=native-qt/real/fresh34/src/core/Release/AMD64
mapfile -t libs < <(sed -n 's/^build \(prebuilt_rustc_sysroot\/[^:]*\): copy .*/\1/p' "$out/toolchain.ninja" | tr -d '\r')
test "${#libs[@]}" = 24
ninja -C "$out" -j1 "${libs[@]}" protoc.exe cppgen_plugin.exe protozero_descriptor_diff.exe protozero_plugin.exe
python -B -u port/tests/qt6-webengine/chromium-160/response_files.py "$out" --check
python -B -u port/tests/chromium-160/check_media.py --pdfium --prefix "$(cygpath -am /ucrt64)" --chromium native-chromium/fix33 --electron native-electron/fix34 --qt "$out"
```

### System library checks

The revision 19 graphs on Linux and Windows passed the check for 38
common system library flags. All four links retained the 44 shared SDK
imports. Scanning the native inputs found three Chromium XML adapters and
six ZIP and compression adapters per application. The check accepts these
and rejects sources, objects and archives from the bundled libraries.
For example, adding a private zlib archive alongside `-lz` fails.

The Windows probe compiled Chromium's XML reader, writer, XML utilities
and portable gzip helper in each configuration. It recovered the original
text with XML escaping after compression and decompression. Corrupting
the gzip CRC produced `Z_DATA_ERROR`. Each of the four probes loaded
`libxml2-16.dll` and `zlib1.dll` from the installed UCRT64 prefix alongside
the eight DLLs above. All three PDFium conversion tests also passed.
This tests the adapters in small executables. The complete application
links and runtime checks remain open.

```sh
out=native-qt/real/fresh34/src/core/Release/AMD64
prefix="$(cygpath -am /ucrt64)"
apps=(--prefix "$prefix" --chromium native-chromium/fix33 --electron native-electron/fix34 --qt "$out")
python -B -u port/tests/chromium-160/check_graph.py "${apps[@]}" --v8-config "$prefix/share/v8-c160/v8-sdk-config.json" --qt-probe native-qt/url-out
python -B -u port/tests/chromium-160/check_media.py --pdfium --xml-gzip "${apps[@]}"
python3 -B tests/chromium-160/test_shared.py
python -B port/tests/chromium-160/test_shared.py ElectronBuild SourceComparison LinkGraph
```

The expanded test suite passed 61 checks on Linux and 52 on Windows.

### Live DLL audit controls

The module audit passed 15 tests on Windows and Linux. They cover mixed
versions, copied DLLs, duplicate codecs, the exact Chromium version, both
renderer modes, and missing, lost or ambiguous trace evidence.

```sh
python3 -B tests/v8-chromium/test_modules.py
python -B port/tests/v8-chromium/test_modules.py
node --check tests/v8-chromium/electron.cjs
python3 -B tests/v8-chromium/run_browser.py ~/.cache/ms-playwright/chromium-1217/chrome-linux64/chrome
```

In the Linux control, DevTools reported three renderer processes. The
page that ran WebGL and AV1 was the third one. The Chromium driver now
records a User Timing mark on the test page and matches its trace PID
against the live renderer list. The Windows c160 check uses the same
module snapshot for the engine DLL, SDK and codecs. The two renderer
modes still need to run against the completed c160 DLLs.

On a repeat run, Windows returned `ERROR_BAD_LENGTH` while the probe
enumerated DLLs. The driver now retries
[that snapshot error](https://learn.microsoft.com/en-us/windows/win32/api/tlhelp32/nf-tlhelp32-createtoolhelp32snapshot)
up to 19 times with 50 ms delays. Other errors still fail immediately.
Three consecutive runs of the four media probes then passed.

A Linux Chromium 147 control passed WebGL 1 and 2, encoded one AV1 key frame and decoded
it to RGBA `[250, 144, 57, 255]` from `[250, 144, 56, 255]`.
On Windows the older installed Electron 38.5.0-1 lost its GPU process
with exit code 34. The staged 38.5.0-3 control passed both WebGL checks
and loaded 37 c140 DLLs from the system directory in each of the browser,
renderer and GPU processes. Enabling the c160 media fixture for this control
decoded one frame with RGBA `[248, 145, 54, 255]`. When extended to all seven
system media libraries, the audit correctly rejected Electron 38. It
loaded six but lacks libFLAC. Its executable has no libFLAC import.
Both Chromium 160 DLL link commands, Electron 46 and Qt WebEngineCore
passed the eight-library link check with Little CMS. Verifying DLL paths in the running
applications requires the finished builds.

The older Chromium 159 control with sandboxing
enabled started its browser and GPU, then lost the DevTools connection
while enabling the page. No renderer result was obtained for that
control. A repeat with the install-file permissions fixed cleared
Chromium's executable access error. The 159 GPU process still failed
with `0xc0000005` and the storage utility with `0xc0000142`.
The Qt `--installed` check ran the linked control on the Windows
desktop with `QT_PROBE_CONTROL=1` in the parent environment. The driver
cleared the override and correctly rejected the installed 140.0.7339.225
runtime when the test expected 160.0.8195.45.
The three c160 applications still need their own runtime checks.

### Open release work

Full UCRT64 builds started on 22 December. The following commands run
the application targets in the prepared trees. They are separate from
the successful component checks above.

```sh
ninja -C native-chromium/out -j1 -k 4 chrome
ninja -C native-electron/out -j3 -k 5 electron
ninja -C native-qt/real/qt-build -j1 -k 3 WebEngineCore
```

The resumed builds use the following commands. Qt's nested Ninja
process uses two jobs. The outer CMake target also builds the helper,
dictionary tool and remaining Qt modules.

```sh
ninja -C native-chromium/out -j2 -k 2 chrome
ninja -C native-electron/out -j2 -k 2 electron
NINJAFLAGS="-j2 -k 2" ninja -C native-qt/real/qt-build -j1 -k 2
```

The full-target dry runs passed. They scheduled 45,030 Chromium,
32,158 Electron and 33,839 Qt GN actions at the time of each run.
These counts depend on existing outputs. The Qt CMake dry run also
passed, including the final link command.

```sh
ninja -C native-chromium/out -n -j2 chrome
ninja -C native-electron/out -n -j2 electron
ninja -C "$out" -n -j2 QtWebEngineCore
ninja -C native-qt/real/qt-build -n WebEngineCore
```

The full builds still need to compile all remaining sources, resolve
any link failures and pass the application packaging checks. Verify
the installed DLL paths in each live browser, renderer and GPU process.
Exercise the sandbox, WebGL, media, Electron native modules, Qt profiles,
permissions, PDF output and shutdown. None of the three application
candidates has been released.
