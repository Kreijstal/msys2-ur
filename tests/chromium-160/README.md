# Chromium 160 source integration for UCRT64

The source of record for Chromium, Electron and Qt WebEngine is
[Chromium 160.0.8195.45 lite](https://commondatastorage.googleapis.com/chromium-browser-official/chromium-160.0.8195.45-lite.tar.xz).
[Electron 46.0.0-beta.6](https://github.com/electron/electron/blob/v46.0.0-beta.6/DEPS)
pins this revision. The application recipes here are candidates. Keep the
released application recipes in place until the tests below pass.

## What is shared

* [v8-c160](../../mingw-w64-v8-c160) builds V8 16.0.141.27 once as DLLs.
  It includes Electron's seven V8 patches, 40 embedder slots and its
  patch fingerprint. The engine includes the startup snapshot. All three
  consumers must agree on the resolved flags and header definitions.
* [chromium-base-c160](../../mingw-w64-chromium-base-c160) owns the common
  MinGW patch series, system library replacements, build settings and the
  base, Mojo and IPC DLLs. Its installed integration directory provides
  the shell functions used by each consumer. The SDK records the hashes
  of compiled source and generated inputs. The gate rebuilds the generated
  headers and checks them before the product build. Only the build date and
  product version headers can differ.
* Share the archive through makepkg's SRCDEST. Each product gets a separate
  disposable extraction. Apply the common patches first, then the frontend
  patches, then replace the bundled dependencies. The installed V8 SDK
  supplies Chromium's engine headers, tools, import libraries and DLLs.
  Node's own V8 source tree is removed. Node uses the matching Chromium
  profiling scripts and inspector protocol.
* The remaining Chromium targets, including Blink and content, still build
  in each application. Qt and Electron have separate frontend patches and
  feature settings. Sharing all of their compiled objects would require
  a compatible build configuration and a checked binary interface.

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
base SDK before building the two application candidates. The last two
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
```

The [Qt checks](../qt6-webengine/chromium-160/README.md) generate a Qt core
graph. Set QT_OUT to its GN output directory. With the three GN builds
available, compare the effective compiler inputs, final link rules and V8
configuration. Provide the optional URL probe graph with `--qt-probe`.
The Electron check generates its resources and Mojo bindings, checks the
native module ABI, compiles Node's js2c and generates the builtin sources.

```sh
export NODEJS_EXECUTABLE="$(cygpath -m "$MINGW_PREFIX/bin/node.exe")"
export ELECTRON_V8_EMBEDDER_STRING="-electron.27ffcd7390799f67"
export RUSTC_BOOTSTRAP=1
python -B tests/chromium-160/check_electron.py tests/chromium-160/electron/src/out --js2c
python -B tests/chromium-160/check_graph.py \
    --v8-config "$MINGW_PREFIX/share/v8-c160/v8-sdk-config.json" \
    --chromium tests/chromium-160/chromium/src/out \
    --electron tests/chromium-160/electron/src/out --qt "$QT_OUT"
```

## Validation boundaries

The initial Windows graph tests used real V8 producer settings, a
temporary import map and placeholder library paths. This checks GN
resolution before the SDK is installed. Those paths must never be used
to link or package a product. The isolated Windows Node, Qt and Rust
generator tests use targets independent of the placeholder libraries.

For release, repeat the graph checks against the installed SDK. Require
the base header gate, package checks and a launch of each product on
Windows 11. Inspect PE imports and the actual loaded modules in renderer
and GPU processes. Check both WebGL versions, media playback, Electron's
Node version and native modules, plus Qt's renderer and profile tests.
A generated graph alone cannot establish that the products share DLLs
at runtime.
