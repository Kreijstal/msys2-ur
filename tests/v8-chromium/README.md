# V8 / Chromium acceptance

## Shared software WebGL in Electron and Chromium

Electron 38.5.0-3 and Chromium 159.0.8154.34-4 use the same UCRT64
`swiftshader>=2026.10.14-2` and `vulkan-loader` packages. Each application
keeps its own ANGLE version and matching Chromium base and V8 packages.
ANGLE resolves `bin/vulkan-1.dll` and `share/vulkan/icd.d/vk_swiftshader_icd.json`
relative to its module. The manifest locates `bin/vk_swiftshader.dll`.
All three paths use the same installation prefix.

Run the packaging checks on a host with Python and Bash. They use small
fixtures to exercise the actual package functions, including stale Vulkan
files in the build output.

```sh
python3 -B tests/v8-chromium/test_swiftshader.py -v
```

Run the following checks from the repository root in a non-elevated UCRT64
desktop session. The Windows Vulkan loader can ignore driver selection in
an elevated process. Both tests select software WebGL only for a local test
page, clear external Vulkan driver overrides, verify WebGL 1 and 2 pixel
readback, and check the paths of both DLLs in the GPU process.
See the [Chromium 160 instructions](../chromium-160/README.md#sandbox-and-live-sdk-checks)
for the candidate builds. Use `--slot c159` for Chromium 159 or set
`CHROMIUM_TEST_SLOT=c140` for Electron 38 to check the shared SDK in
the browser, renderer and GPU. When staging the Electron application
separately, point `CHROMIUM_TEST_BIN` at the installed Windows bin path.
With c160 the two drivers and Qt's profile test also run the same
WebCodecs AV1 encode/decode check. A successful decode must reproduce
the original colour within 12 levels per channel. The renderer must
load the prefix's libaom, dav1d, FFmpeg (avcodec, avformat and avutil),
Opus, FLAC and Little CMS DLLs. The driver checks file identity and rejects mixed
versions of a library.

### Electron 38

```sh
(
  profile=$(mktemp -d) || exit 1
  trap 'rm -rf -- "$profile"' EXIT
  unset ELECTRON_RUN_AS_NODE
  /ucrt64/lib/electron/electron.exe --user-data-dir="$(cygpath -m "$profile")" \
    --enable-logging=stderr "$(cygpath -m "$PWD/tests/v8-chromium/electron.cjs")"
)
```

### Chromium 159

This test encodes and decodes one AV1 key frame and checks the renderer's libaom
path. It requires Python's `websocket-client`. The current driver keeps
the browser sandbox enabled. The last 159 control run lost the DevTools
connection before the page test could run.

```sh
python -B tests/v8-chromium/run_browser.py /ucrt64/lib/chromium/chrome.exe
```

To test the source-built archives, stage both applications, SwiftShader and the
Vulkan loader under a common root. Substitute the staged executable paths
in the commands above. For Chromium, add `--system-bin /ucrt64/bin` when
using the installed libaom.

## V8 SDK

Run the configuration gate tests without building the engine:

```sh
python tests/v8-chromium/test_sdk.py -v
python tests/v8-chromium/test_gn_gate.py -v
python tests/v8-chromium/test_link_evidence.py -v
gn format --dry-run mingw-w64-v8-c140/system_v8_targets.gni
bash -n mingw-w64-v8-c140/PKGBUILD
```

The GN tests use clearly identified temporary fixtures, not binary validation.
They verify that external mode omits bundled implementation sources, that
bundled mode still generates without an SDK, and that incompatible packages
fail during GN generation.

After staging or installing the real package, run native UCRT64 consumers from
a directory outside the producer source/build tree:

```sh
python tests/v8-chromium/run_sdk.py --prefix E:/msys64/ucrt64 --out E:/v8-sdk-check
```

This checks payload hashes and compiles/runs shared and monolithic embedders,
cppgc allocation/tracing/finalization and heap-base exports. The embedder checks
JavaScript, asynchronous jobs, WebAssembly, ICU and snapshot creation/restoration.
Both linkage modes also record real V8 GC events through Perfetto. The static
executables must not import any V8 component DLL.
The installed `mksnapshot` must also produce a nonempty consumer snapshot.

For the consumer acceptance, first build the bundled `content_shell` control.
Qt's source distribution omits files required by that target. Restore its
missing harness inputs from checksum-pinned upstream sources before building:

```sh
python tests/v8-chromium/restore_control.py --chromium /path/to/chromium \
  --cache /path/to/source-cache
```

For the Qt 6.11.2 MinGW control, apply the existing WebEngine port first,
including the libaom configuration rebase for 6.11.2. The additional fixes in
`control-mingw/` numbered 0126–0129 come from the newer local Qt WebEngine core recipe; their
original paths and hashes are recorded in `control-mingw/provenance.json`.
Patch 0126 omits a zstd hunk already provided by the earlier control patches;
the provenance records both the original and adapted checksums.
Apply them to both consumers, in order, from the Qt source root:

```sh
for fix in /path/to/tests/v8-chromium/control-mingw/*.patch; do
  patch --batch --forward --fuzz=0 -p1 -i "$fix"
done
```

These fix missing Windows source/link inputs, MinGW COM implementations,
shell PIDL ownership without ATL, and a Windows macro collision in Blink's
image encoder. Patch 0126 also retains the existing port's limitations for
preview DirectComposition interfaces, NPU/DirectML discovery, XPS output and
native geolocation. Use the same patches for bundled and system V8 so the
comparison keeps those platform settings identical. The newer recipe's
separate protected-memory and Qt sandbox workarounds are not in this series.
Patch 0132 restricts GoogleTest's `/wd4800` compiler option to MSVC; GCC builds
retain the same GoogleTest sources and definitions.
Patch 0133 supplies the documented roaming-profile flag missing from older
MinGW headers, retaining Chromium's existing policy profile classification.
Patch 0134 adapts the restored 140 test support to Qt's backported
interfaces and builds it with GCC: MinGW header gaps, MSVC-only libraries,
flags, ATL and WRL kept to MSVC, WebRTC and screen capture off as configured,
`-municode` for windowed entry points, and `-lfoo.lib` rewritten by the link
wrapper. Patch 0135 restores Chromium's own Windows platform layer, which
QtWebEngineCore normally replaces: aura views, `WinWindow`, the cursor
factory, a `ScreenWin` for the aura-only shell, the touch UI controller,
resources, fonts and the upstream viz output devices. Where the Windows implementation needs ATL, OLE
or Qt-changed headers it uses Chromium's generic one: in-memory clipboard and
drag data, non-platform accessibility.

Build with `NODEJS_EXECUTABLE` set, as Qt's ninja wrapper does, and run the
shells with `/ucrt64/bin` on `PATH`. Run GN and ninja only in a UCRT64 login
shell. Elsewhere pkgconf reports `ucrt64/bin/../include` paths, so a
regeneration changes every pkg-config consumer's flags and rebuilds them.

The helper preserves existing Qt security backports and MinGW port changes.
`control-inputs.json` records every restored archive or individual file.
The restored inputs include policy templates and Perfetto's test helpers,
which Qt's archive omits even though `content_shell` needs them.
Gitiles archives use the same complete-payload SHA-256 verifier as the producer because
their tar timestamps change on download. Gitiles individual files are decoded
from base64 before their byte checksum is verified.

Then configure a fresh system-V8 output with the same ABI settings, apply the
integration and make bundled `v8/include`, `v8/src` and equivalent generated
implementation inputs inaccessible. Retain the GN metadata. Two inputs stay
available. Blink's DevTools protocol build reads V8's `js_protocol.pdl` and its
stable `js_protocol-1.*.json` baselines; take them from the producer's V8
source archive. `third_party/node` must be a real directory: Node resolves a
junction to its target, which puts TypeScript's libraries outside the source
root. Build the system consumer with compilation database export and retained
linker response files:

```sh
gn gen out/system --export-compile-commands
ninja -C out/system -d keeprsp -k0 content_shell
python tests/v8-chromium/audit_build.py --chromium /path/to/chromium \
  --out /path/to/chromium/out/system \
  --manifest E:/msys64/ucrt64/share/v8-c140/build-manifest.json
python tests/v8-chromium/run_shell.py \
  --bundled /path/to/out/bundled/content_shell.exe \
  --system /path/to/out/system/content_shell.exe --evidence /path/to/evidence
python tests/v8-chromium/run_tracing.py \
  --bundled /path/to/out/bundled/content_shell.exe \
  --system /path/to/out/system/content_shell.exe \
  --manifest E:/msys64/ucrt64/share/v8-c140/build-manifest.json \
  --evidence /path/to/evidence
```

The audit rejects compiled bundled engine/collector sources and a second
Perfetto tracing muxer, requires an
external V8 import library in the executable's actual linker command or its
retained response files, and an actual V8 DLL import
in the initial non-component consumer, and checks deployed component hashes.
The web test covers JS, async, Wasm, ICU, DOM wrappers and GC. Publication also
requires V8 GC events to reach the browser's tracing session and each system
renderer to load the package's actual V8 DLL. The tracing check requires the
native Python `websocket-client` module. Record the resolved GN flags,
compiler/link evidence and these results; passing fixture tests alone is
insufficient.

`evidence-20261112/` records this acceptance for the Qt 6.11.2 control against
`mingw-w64-ucrt-x86_64-v8` 14.0.365.10-1: both GN argument files, the audit,
both web test results, GC trace event counts and each renderer's loaded
modules. Both renderers of the system shell load the package's `libv8.dll`
(identical SHA-256).

`-k0` lets independent build actions finish when a source fails, collecting
compiler errors for a repair batch. Acceptance still requires a successful
build and every runtime check above.
