# Chromium 160 source integration for UCRT64

The source of record for Chromium, Electron and Qt WebEngine is
[Chromium 160.0.8195.45 lite](https://commondatastorage.googleapis.com/chromium-browser-official/chromium-160.0.8195.45-lite.tar.xz).
[Electron 46.0.0-beta.6](https://github.com/electron/electron/blob/v46.0.0-beta.6/DEPS)
pins this revision. The application recipes here are candidates. Keep the
released application recipes in place until the tests below pass.
See the [Windows build results and open work](validation.md).

## Matching source forks

The `mingw/160` branches carry the common MinGW port. The package applies
the same changes to the pinned source archive. The Electron and Qt
overlays stay in their respective recipes.

| Fork | Upstream revision | Port commit | Files changed |
| --- | --- | --- | ---: |
| [Chromium](https://github.com/Kreijstal/chromium/tree/mingw/160) | [160.0.8195.45](https://github.com/chromium/chromium/commit/c939902b6dafdbe4085a31c5703569f2efd56588) | [7dbdea06](https://github.com/Kreijstal/chromium/commit/7dbdea06998c078170010e3363857081fe64a70e) | 1,466 |
| [ANGLE](https://github.com/Kreijstal/angle/tree/mingw/160) | [69076251](https://github.com/google/angle/commit/69076251d8de236eae14cafed2ce9ea2a2496079) | [f7f40bf5](https://github.com/Kreijstal/angle/commit/f7f40bf5bed22b37b667126796837d9bec994836) | 9 |

To check the full Git trees from a Linux checkout, set `CHROMIUM_FORK`
and `ANGLE_FORK` to clones containing both commits in the corresponding
row. The temporary indexes leave both checkouts untouched.

```sh
set -e
patches="$PWD/mingw-w64-chromium-base-c160"
verify_port() (
  tmp=$(mktemp -d)
  trap 'rm -rf -- "$tmp"' EXIT
  export GIT_INDEX_FILE="$tmp/index"
  cd "$1"
  git read-tree "$3"
  git apply --cached --whitespace=nowarn "$patches/mingw-$2.patch"
  git diff-index --cached --exit-code "$4" --
)
verify_port "$CHROMIUM_FORK" chromium c939902b6dafdbe4085a31c5703569f2efd56588 7dbdea06998c078170010e3363857081fe64a70e
verify_port "$ANGLE_FORK" angle 69076251d8de236eae14cafed2ce9ea2a2496079 f7f40bf5bed22b37b667126796837d9bec994836
```

## What is shared

* [v8-c160](../../mingw-w64-v8-c160) builds V8 16.0.141.27 once as DLLs.
  It includes Electron's seven V8 patches, 40 embedder slots and its
  patch fingerprint. The engine includes the startup snapshot. All three
  consumers must agree on the resolved flags and header definitions.
* [chromium-base-c160](../../mingw-w64-chromium-base-c160) owns the common
  MinGW patch series, system library replacements, build settings and the
  base, Mojo, IPC and Protobuf DLLs. It installs its own `protoc`,
  `cppgen_plugin`, `protozero_plugin` and `protozero_descriptor_diff`
  under `share/chromium-base-c160/bin`. Its integration directory provides
  the shell functions used by each consumer. The SDK records the hashes
  of compiled source and generated inputs. The gate rebuilds the generated
  headers and checks them before the product build. Only the build date and
  product version headers can differ.
* Share the archive through makepkg's SRCDEST. Each product gets a separate
  disposable extraction. Apply the common patches first, then the frontend
  patches, then replace the bundled dependencies. The installed V8 SDK
  supplies Chromium's engine headers, tools, import libraries and DLLs.
  Node's own V8 source tree is removed. Node uses the matching Chromium
  profiling scripts and inspector protocol. GN stages installed tools and
  their DLLs in the build directory. The application packages omit those
  copies. Test DLL resolution in a directory containing only the executable.
* The remaining Chromium targets, including Blink and content, still build
  in each application. This also applies to private Perfetto helpers and
  generated message types. Qt and Electron have separate frontend patches and
  feature settings. Sharing all of their compiled objects would require
  a compatible build configuration and a checked binary interface.

The application recipes test the files that would ship in an isolated
directory. Chromium exercises both renderer modes with separate profiles.
Electron checks its Electron, Chromium and Node versions in Node mode. The
SDK DLLs, Vulkan loader and SwiftShader come from the UCRT64 prefix.
Both recipes install locale packs without the build metadata. Chromium
also ships its version manifest, media engagement data and isolated web
app key distribution. Electron installs its default app archive. Run
`python -B tests/chromium-160/test_shared.py ApplicationStaging LinkGraph.test_application_resources`
to check the staging rules without a full link.

## Reproduce the checks

From the repository root on Linux, put the five archives named by the base
and Electron recipes in a common source cache. The replay verifies the
hashes, extracts the source, applies the patches and checks unbundling.
It needs Python, GNU patch, Git and bsdtar. Use a new work directory.

```sh
python3 -B tests/chromium-160/test_shared.py -v
bash tests/chromium-160/replay.sh "$SRCDEST" "$work"
```

On UCRT64, build the packages in dependency order. Install the resulting
V8 package in the test prefix before building the base SDK. Install the
base SDK before building the three application candidates. Building them
requires at least release 19 of the 160.0.8195.45 base package. It
includes the fix for the separate renderer link, Dawn's Win32 surface
support and the AppContainer setup tool. The last three
packages have the normal application names. Test them in a disposable
prefix. No prebuilt Electron, Qt WebEngine or Chromium application is an
input to the builds.

```sh
export MINGW_ARCH=ucrt64 NINJAFLAGS="-j2 -k 2"
(cd mingw-w64-v8-c160 && V8_BUILD_JOBS=2 makepkg-mingw -s)
# After installing v8-c160
python -B tests/v8-chromium/run_sdk.py --slot c160 --prefix "$MINGW_PREFIX" --out "$PWD/v8-consumers"
(cd mingw-w64-chromium-base-c160 && makepkg-mingw -s)
# After installing chromium-base-c160
(cd tests/chromium-160/chromium && makepkg-mingw -s)
(cd tests/chromium-160/electron && makepkg-mingw -s)
(cd tests/qt6-webengine/chromium-160 && makepkg-mingw -s)
```

To test integration before a full application build, prepare each recipe
with `makepkg-mingw -so`. Run the following in a UCRT64 shell at the root
of this repository. The [Qt checks](../qt6-webengine/chromium-160/README.md)
also compile the Qt API and verify the CMake link inputs.

```sh
source "$MINGW_PREFIX/share/chromium-base-c160/integration/prepare.sh"
chrome="$PWD/tests/chromium-160/chromium/src"
electron="$PWD/tests/chromium-160/electron/src"
qt="$PWD/tests/qt6-webengine/chromium-160/src"
chromium_configure "$chrome/chromium-160.0.8195.45" "$chrome/out" chromium ""
chromium_configure "$electron/chromium-160.0.8195.45" "$electron/out" electron "$electron/args.gn"
bash "$qt/configure.sh" "$qt/qtwebengine-282bb323d15c8bc6e9518421e365bfbede10b45b" "$qt"
QT_OUT="$qt/qt-build/src/core/Release/AMD64"
```

Compare the effective compiler inputs, final link rules and V8 configuration.
`--prefix` checks the import libraries and the four generator paths against
the installed manifests. It also rejects private objects for shared base
targets and checks that the corresponding GN archives stay empty. The
Rust C++ bridge remains local because base does not export it. Provide
the URL probe graph with `--qt-probe`. Stage all four generator executables
in each fresh graph before checking it. Run the staging step only when
Ninja is idle in the corresponding output directory.
The Electron check generates its resources and Mojo bindings, checks the
native module ABI, compiles Node's js2c and generates the builtin sources.

```sh
export NODEJS_EXECUTABLE="$(cygpath -m "$MINGW_PREFIX/bin/node.exe")"
export ELECTRON_V8_EMBEDDER_STRING="-electron.27ffcd7390799f67"
export RUSTC_BOOTSTRAP=1
for out in "$chrome/out" "$electron/out" "$QT_OUT"; do
    ninja -C "$out" -j2 protoc.exe cppgen_plugin.exe protozero_descriptor_diff.exe protozero_plugin.exe
done
python -B tests/chromium-160/check_electron.py tests/chromium-160/electron/src/out --js2c
python -B tests/chromium-160/check_graph.py \
    --prefix "$MINGW_PREFIX" \
    --v8-config "$MINGW_PREFIX/share/v8-c160/v8-sdk-config.json" \
    --chromium tests/chromium-160/chromium/src/out \
    --electron tests/chromium-160/electron/src/out --qt "$QT_OUT"
python -B tests/chromium-160/compare_sources.py \
    --chromium "$chrome/out" --electron "$electron/out" --qt "$QT_OUT" \
    --report "$chrome/out/source-differences.json"
```

The graph check includes both browser DLLs and the launcher dependencies.
MinGW pulls every member of `common_lib` into each DLL. The check requires
that archive to provide `ChromeContentClient` exactly once per DLL and
rejects an extra object on either link line.
It rejects MSVC warning switches on Blink's generated CSS sources and
Dawn's UWP surface code in each MinGW build. It checks that Dawn retains
the OpenGL and Vulkan backends.
The four application links must include the same 38 system library flags.
These cover media, compression, XML, image formats, fonts and other shared
dependencies. The check scans the inputs for bundled library sources,
objects and archives even when the linker also has the system flag.
Chromium's adapters under `third_party/zlib/google` and
`third_party/libxml/chromium` are expected. PDFium's ICC transform and
its callers must select the system Little CMS header. The Qt URL probe
needs only a subset of the application libraries.

The source report expands the GN jumbo actions and compares SHA-256 hashes
for direct C++ inputs to seven targets. A null value means a product omits
the file. The report lists generated sources separately. Identical direct
sources may still include different headers or use different compiler flags.

For the full set of C, C++, assembly and Rust source inputs under each
Chromium root, use `--all-inputs`. This reads the application targets
with `ninja -t inputs`. It includes product additions and omits generated
files in the build directory, headers and the separate Qt frontend tree.
The [recorded fingerprint](validation.md#native-source-inventory) covers
each product, relative path and file digest. Omit `--expect` to record
a fresh inventory when changing the version or the product patches.
The command writes the report even when the fingerprint differs.

```sh
python -B tests/chromium-160/compare_sources.py --all-inputs \
    --chromium "$chrome/out" --electron "$electron/out" --qt "$QT_OUT" \
    --report "$chrome/out/native-inputs.json" \
    --expect 0840b49314fd174a3d0c31fc92bf9bab00427df0a6478b4933129da2dce70a0b
```

The frontend checks compile selected sources from the original Ninja
rules into a separate directory. Append source basenames to narrow a run.
Use `--frontend` to discover the direct C++ compile rules for
`chrome_initial`, `electron_lib` or `QtWebEngineCore` in the active graph.
The check generates missing sources and headers and includes moc files.
Add `--syntax-only` for a compiler check without object generation.
Diagnostics go to `syntax-check` under the output directory. Object builds
use `private-check`. Both modes exit with an error on any failed source.

```sh
python -B -u tests/chromium-160/check_objects.py chromium "$chrome/out" --frontend --syntax-only
python -B -u tests/chromium-160/check_objects.py electron "$electron/out" --frontend --syntax-only
python -B -u tests/chromium-160/check_objects.py qt "$QT_OUT" --frontend --syntax-only
```

The Chromium startup check compiles the browser and renderer delegates
with their own GN flags. It links each DLL's direct C++ objects with
the content client and its PDF constants. It checks the entry point
and the call to `content::ContentMain` before the full DLLs are ready.

```sh
python -B -u tests/chromium-160/check_objects.py chromium "$chrome/out" --chromium-startup
```

Check Electron's Windows launcher, browser startup and Node mode with a
12-object partial link. After compiling Electron's own objects, the
second command links all the C++ inputs under `obj/electron`, checks for
unresolved frontend calls and verifies V8 references against the installed
import libraries. The larger test uses existing objects only. To check a
separate build, pass `--objects DIR` with the same `obj/electron` layout.

```sh
python -B -u tests/chromium-160/check_objects.py electron "$electron/out" --electron-startup
python -B -u tests/chromium-160/check_electron.py "$electron/out" --link-frontend --prefix "$MINGW_PREFIX"
```

Run `python -B -u tests/chromium-160/check_objects.py qt "$QT_OUT" --qt-factories`
to compile five objects and link them with `ld -r`. The test checks that
Qt creates the embedded view, Chromium supplies the Windows font list and
drag data provider, and only the three-argument Vulkan factory is defined.
It also checks the Qt and Win32 backend references for hardware Vulkan
and SwiftShader.

Run `python -B -u tests/chromium-160/check_objects.py qt "$QT_OUT" --qt-services`
to check the profile, sign-in and WebRTC objects together. The test
requires the Chromium network callback helper, profile metrics factory
and both OAuth feature definitions. It rejects references to Chrome's
desktop profile manager, global browser process and account services
that Qt does not provide.

Run `python -B -u tests/chromium-160/check_objects.py qt "$QT_OUT" --qt-push`
to partially link 22 push, notification and profile objects. This verifies
the Qt permission callbacks, the Chromium messaging drivers and the Windows
key provider. It rejects dependencies on Chrome browser windows, its global
browser process and its notification services.

Run `python -B -u tests/chromium-160/check_objects.py qt "$QT_OUT" --qt-printing`
to link the seven Qt and Chromium print objects. This checks the
document spooler, Qt locale and job manager and rejects Chrome's
out-of-process printer query and PDF conversion services.

Run `python -B -u tests/chromium-160/check_objects.py qt "$QT_OUT" --qt-devtools`
to partially link the 19 inspector objects. This checks that the Qt
delegate, WebUI, navigation, file helper, visual logging and HTTP dispatcher
are present without pulling in Chrome desktop services. The profile test
checks the actual inspector after the WebEngine DLL has been built.

Run `python -B -u tests/chromium-160/check_objects.py qt "$QT_OUT" --qt-accessibility`
to check the Qt accessibility factories alongside Chromium's tree and
manager code. It also checks the accessibility page and spellchecker
against the Qt profile.

Run `python -B -u tests/chromium-160/check_objects.py qt "$QT_OUT" --qt-spellcheck`
to check that the Windows spelling host links to Chromium's request
handler and dictionary service.

Run `python -B -u tests/chromium-160/check_objects.py qt "$QT_OUT" --qt-capture`
to check five WebRTC and desktop capture objects. The Windows desktop
test in the Qt recipe links the same window policy object and changes
capture protection on a test window without reading its contents.

Run `python -B -u tests/chromium-160/check_objects.py qt "$QT_OUT" --qt-extensions`
to check both extension registries and link their providers, schemas and
17 handlers. The test rejects duplicate or unexpected registrations,
missing implementations and dependencies on Chrome's tab manager,
diagnostic uploader or new-tab page.

Use `--jumbo` to compile the generated C++ units in content/browser,
extensions/browser, net, services/network, Blink core and Blink platform.
This keeps the include order chosen by GN, so it catches collisions that
individual source checks miss. The checker requests any generated C++
members before scanning for missing headers. Omit the names to select all
six targets. Run on a prepared, idle Ninja output directory.

The same file can land in a different unit when the Qt source tree moves.
`--jumbo-regressions` finds the units containing the 15 source paths
covered by the revision 13 and 14 fixes. It checks each unit once and
fails if a path is missing or ambiguous. To select other members, pass
Chromium-relative paths to `--jumbo`. Unit names still work.

```sh
python -B -u tests/chromium-160/check_objects.py chromium "$chrome/out" --jumbo-regressions --syntax-only
python -B -u tests/chromium-160/check_objects.py electron "$electron/out" --jumbo-regressions --syntax-only
python -B -u tests/chromium-160/check_objects.py qt "$QT_OUT" --jumbo-regressions --syntax-only
python -B -u tests/chromium-160/check_objects.py qt "$QT_OUT" --jumbo --syntax-only third_party/blink/renderer/core/editing/visible_units.cc
```

The early browser test links a small executable against the actual
`chrome_elf` import library, passes it a temporary profile and verifies the
loaded base, allocator and Abseil modules. The Autofill check uses each
product's own generator sources with the installed ICU and base DLLs,
verifies two non-ASCII country names and compares the full outputs.

```sh
python -B tests/chromium-160/check_objects.py chromium "$chrome/out"
python -B tests/chromium-160/check_objects.py electron "$electron/out"
python -B tests/chromium-160/check_objects.py qt "$QT_OUT"
bash tests/chromium-160/check_character_data.sh "$chrome/out" "$electron/out" "$QT_OUT"
bash tests/chromium-160/check_country_names.sh "$chrome/out" "$electron/out" "$QT_OUT"
ninja -C "$chrome/out" -j2 chrome_elf.dll chrome_wer.dll chrome_pwa_launcher.exe chrome_proxy.exe
bash tests/chromium-160/check_elf.sh "$chrome/chromium-160.0.8195.45" "$chrome/out"
```

Once the launcher has linked, pass it as the third argument. This adds
six checks for startup with a missing DLL, dispatch to `ChromeMain`
or `ChromeRendererMain` and the paths of all seven shared SDK DLLs the
launcher imports. The test copies the executable into a temporary directory
and builds two small DLLs there. They exercise the launcher's entry point
selection without starting the browser engine. The full browser tests
below still need the production DLLs.

```sh
bash tests/chromium-160/check_elf.sh "$chrome/chromium-160.0.8195.45" "$chrome/out" "$chrome/out/chrome.exe"
```

To compile the browser's WebUI cache lookup before the Blink tools link,
run the following in a prepared UCRT64 build. The check compares the
declared code cache outputs with the JavaScript inputs, runs Chromium's
GRIT formatter in a temporary directory, and uses the GN compile rule for
the renderer object. Only the test object goes into `private-check`.
Add `--headers-only` on a Linux host with a generated MinGW graph to
verify the resource declarations there. The application still generates
its own V8 bytecode, resource maps and packs during the regular build.

```sh
ninja -C "$chrome/out" gen/tools/gritsettings/default_resource_ids
python -B tests/chromium-160/check_webui.py "$chrome/chromium-160.0.8195.45" "$chrome/out"
```

The character data check links Blink's generator from each product's
object with the installed base and ICU libraries. It compares all three
outputs both without a local ICU data file and with the empty placeholder
created by an unbundled build.

To exercise the system FFmpeg decoders in each prepared graph, run the
audio check below in UCRT64. It builds each product's FFmpegGlue and decoder
selection code with GCC link-time optimization. The probe opens a
two-track Matroska file through Chromium's in-memory protocol and
checks that the tracks keep their own codecs.
The probe decodes mono MP3, Opus, FLAC and AAC samples with the installed
DLLs. It checks that Chromium rejects ALAC even when the library supports
it. A second path reads a tone through Chromium's libFLAC sound handler
and checks its sample rate, duration and amplitude. This test requires
FFmpeg with the libmp3lame and libopus encoders.

```sh
python -B tests/chromium-160/check_audio.py "$QT_OUT" "$electron/out" "$chrome/out"
```

Once the three builds have staged their Rust runtime libraries, check
the system media imports using each application linker's library list.
The two Chromium probes and the Electron probe use Chromium's MinGW
wrapper. The Qt probe passes the exported external libraries directly
to g++, as CMake does, and checks the CMake copy when present. It omits
the product's local Rust crates, which may still be compiling.
Each uses all seven media libraries and creates an sRGB profile with
Little CMS. The test compares loaded DLLs to installed files by identity.
With `--pdfium`, it also builds PDFium's ICC transform and allocator
using each product's flags. It checks an invalid profile, a floating-point
RGB conversion and a two-pixel BGR scanline.
With `--xml-gzip`, it compiles Chromium's XML reader, writer, XML utilities
and portable gzip helper using the product's GN commands. It writes XML
with escaped characters, compresses it, reads it back and rejects a bad
gzip checksum. It also checks the loaded libxml2 and zlib DLLs.

```sh
python -B tests/chromium-160/check_media.py --pdfium --xml-gzip --prefix "$MINGW_PREFIX" \
    --chromium "$chrome/out" --electron "$electron/out" --qt "$QT_OUT"
```

To test the Node embedder separately in UCRT64, build the test executable
from the Electron graph. The test links the same `libnode` source set as
Electron. The host initializes V8 because Electron configures Node to skip
that step. The recipe compiles a Node-API module from `addon.c` for each
host. It imports the functions from that executable and checks the loaded
V8 DLL, an integer round trip and a JavaScript exception. The standalone
host runs first. The package check repeats the test under
`ELECTRON_RUN_AS_NODE=1` after linking Electron.

The bundle tool uses the Windows x64 Node-API binding from
Electron's locked Rolldown dependencies. It runs only during the build.

```sh
# makepkg and replay.sh stage addon.c. For a manually prepared tree use
test -f "$electron/addon.c" || cp tests/chromium-160/electron/addon.c "$electron/"
ninja -C "$electron/out" -j2 electron_node_probe
(source tests/chromium-160/electron/PKGBUILD
 srcdir="$electron"
 _test_embedding)
```

### WebNN and the native Dawn procedure table

The shared configuration sets `use_dawn=false` and `skia_use_dawn=false`.
LiteRT's ML Drift accelerator still depends on native Dawn. WebNN must
pass the Dawn procedure table to LiteRT when it requests a GPU context.
The check below verifies the references in the WebNN object before the
partial link. The link can include a definition even if its caller is
missing. It then checks the accelerator, dispatch functions and both
graphics backends in the combined object.

```sh
python -B -u tests/chromium-160/check_objects.py chromium "$chrome/out" --webnn-dawn
python -B -u tests/chromium-160/check_objects.py electron "$electron/out" --webnn-dawn
python -B -u tests/chromium-160/check_objects.py qt "$QT_OUT" --webnn-dawn
```

### ANGLE and the Vulkan loader

Run these checks in a non-elevated UCRT64 desktop session. Each uses
the product's ANGLE objects, stages the packaged loader, manifest and
driver in a temporary prefix with spaces in its name, creates a Vulkan
instance and checks both loaded DLLs by file identity. ANGLE resolves
the paths from `lib/chromium`, `lib/electron` or `bin` for Qt. The tests
remove driver overrides from the child process environment.

```sh
python -B tests/chromium-160/check_angle.py chromium "$chrome/out"
python -B tests/chromium-160/check_angle.py electron "$electron/out"
python -B tests/chromium-160/check_angle.py qt "$QT_OUT"
```

### Sandbox and live SDK checks

The three application packages install separate post-transaction hooks.
After installation or a DLL update, each hook runs the SDK's
[`sandbox-access.exe`](../../mingw-w64-chromium-base-c160/sandbox-access.cc).
It follows normal and delayed PE imports in the application's directory
and UCRT64 bin directory. It grants the two Chromium install-file
capabilities read and execute access to the selected binaries and read
access to their resource packs. The capability IDs come from
[Chromium's Windows installer](https://github.com/chromium/chromium/blob/c939902b6dafdbe4085a31c5703569f2efd56588/chrome/installer/setup/configure_app_container_sandbox.cc).
The helper rejects hard-linked files and paths outside the prefix.
It leaves existing grants in place when an application is removed.
Avoid running it on a prefix that contains privately modified libraries.

The transaction test uses its own package root and database. The sandbox
probe and Chromium's package check use temporary copies of the imported
DLLs. The installed applications share the actual prefix DLLs.

Use a regular Windows 11 desktop session and a UCRT64 shell. The small
broker test builds from the prepared Chromium source in a separate GN
output directory. It checks that a child reaches its entry point and
lowers its privileges. It also checks the child's integrity and job,
then repeats the test under AppContainer and Win32k lockdown. The second
child must receive the DLL search path even when MSYS2 spells it `PATH`.
The broker must filter out an unrelated variable starting with `PATH_`.

```sh
bash tests/chromium-160/test_transaction.sh
NINJAFLAGS="-j2" bash tests/chromium-160/sandbox-probe/run.sh \
    "$chrome/chromium-160.0.8195.45" "$chrome/sandbox-out"
```

After installing the candidates, test live processes from the repository
root. The Chromium driver uses Python's `websocket-client`. Both drivers
check the browser, renderer and GPU against the installed SDK. Qt's
profile check runs the linked test executable against the installed
WebEngine DLLs and helper with GPU rendering disabled. It checks the
application and the renderer that decoded the video. All three applications
use the same [local media fixture](../v8-chromium/browser.html) to encode
and decode an AV1 key frame, then verify the decoded pixel. The c160
renderer audit checks the identity of all seven media DLLs and Little CMS
against the installed files and rejects mixed versions.

All three live checks require Chromium `160.0.8195.45`. The Chromium
driver repeats the page test in fresh profiles with `SeparateRendererBinary`
enabled and disabled. A DevTools trace marker identifies the process running
the test page even when spare renderers are present. The driver requires
that process to load the packaged `chrome_renderer.dll` in the enabled
run and `chrome.dll` in the disabled run.

```sh
python -B tests/v8-chromium/run_browser.py /ucrt64/lib/chromium/chrome.exe --slot c160
(
  profile=$(mktemp -d) || exit 1
  trap 'rm -rf -- "$profile"' EXIT
  unset ELECTRON_RUN_AS_NODE
  CHROMIUM_TEST_SLOT=c160 /ucrt64/lib/electron/electron.exe \
    --user-data-dir="$(cygpath -am "$profile")" --enable-logging=stderr \
    "$(cygpath -am tests/v8-chromium/electron.cjs)"
)
bash tests/qt6-webengine/chromium-160/check_profile.sh --installed "$qt/qt-build"
```

The audit requires separate processes with `base`, `ipc`,
`mojo_core_embedder` and `libv8` DLLs for c160. Every loaded DLL with a
Chromium version suffix must resolve to the installed file. A private
copy fails even if the bytes match.

## Validation boundaries

For release, run the graph checks against the installed SDK. Require
the base header gate, package checks and a launch of each product on
Windows 11. Inspect PE imports and the actual loaded modules in renderer
and GPU processes. Check both WebGL versions, media playback, Electron's
Node version and native modules, plus Qt's renderer and profile tests.
A generated graph alone cannot establish that the products share DLLs
at runtime.
