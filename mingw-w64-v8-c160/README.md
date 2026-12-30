# V8 for Chromium 160 consumers (UCRT64)

`mingw-w64-ucrt-x86_64-v8-c160` is V8 **16.0.141.27**, the engine of
Chromium **160.0.8195.45**. V8 and its DEPS inputs come from the official
Chromium lite tarball. `unpack.py` lays them out as a standalone V8 checkout.
The V8 revision is Chromium's DEPS `v8_revision`
`0270a46d728e10b4a1c09f079da0fcf6b4bd2ff8`.

The target is native Windows x64, GCC and the UCRT64 runtime. The `c160`
slot names its DLLs and directories, so it installs beside other V8
packages. Patch 027 adds GN's `component_output_suffix`, which appends
`-c160` to every component DLL.

## Build

Run these commands in an MSYS2 UCRT64 shell.

```sh
cd mingw-w64-v8-c160
makepkg-mingw -s
```

`V8_BUILD_JOBS` controls parallel compilation (default 4). `abi-profile.gn`
defines the interface of the shared engine. The base SDK installs the
matching consumer profile for Chromium, Electron and Qt WebEngine.
V8 compiles in clusters of eight files and uses system ICU and zlib.
The c160 recipe builds only the shared engine.

The Temporal API is enabled. `temporal_capi` and its vendored crates
build with the system Rust (`x86_64-pc-windows-gnu`, patch 030). V8's
Metagen needs libclang, so the profile uses Torque's layouts
(`v8_use_metagen=false`). The standalone build uses V8's built-in SHA-256
implementation. The common profile explicitly sets `v8_use_openssl=false`.

The recipe applies the seven V8 patches from Electron 46.0.0-beta.6 before
the MinGW patches. Electron and Chromium depend on different defaults, so
the common ABI reserves 40 embedder slots, including Node's slot 39, and
uses the patch fingerprint `-electron.27ffcd7390799f67`. An Electron update
requires checking its DEPS, patch fingerprint and embedder flags before
rebuilding all consumers.

The MinGW toolchain and platform patches come from the former c140 recipe, rebased
to this tree. Patches 020 and 021 served Qt's
vendored sources, and V8 16.0 has the per-queue microtask policy API
(`MicrotaskQueue::SetMicrotasksPolicy`) that patch 028 added for Electron.
Perfetto's public headers carry the same MinGW changes as the Chromium 160
port tree, because consumers compare them.

## Installed interface

* `bin/libv8-c160.dll`, `libv8_libbase-c160.dll`, `libv8_libplatform-c160.dll`
  and the tracing runtime `libv8_libperfetto-c160.dll`.
* Corresponding DLL import libraries under `lib/v8-c160`.
* `d8`, `torque`, `torque-language-server` and `mksnapshot` under
  `lib/v8-c160/bin`.
* Public headers under `include/v8-c160`, plus private and generated headers
  under `share/v8-c160/chromium-sdk`.
* `share/v8-c160/build-manifest.json`, including the slot, resolved flags,
  public/private definitions, source identities and payload checksums.
* `share/v8-c160/snapshot_blob.bin`, generated alongside the embedded snapshot
  by the same upstream `mksnapshot` invocation.
* pkg-config modules `v8-c160`, `v8_libbase-c160`, `v8_libplatform-c160`,
  and `cppgc-c160`. The modules expose `sdkdir`,
  `manifest`, `d8`, `torque`, `mksnapshot` and `snapshot_blob` variables.

cppgc and heap-base implementations live in **libv8-c160.dll**. `cppgc-c160.pc`
exposes the shared implementation and its Windows import definitions.
Automatic package stripping is disabled so that the installed files match
their manifest hashes.
