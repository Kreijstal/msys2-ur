# V8 for Chromium 159 consumers (UCRT64)

`mingw-w64-ucrt-x86_64-v8-c159` is V8 **15.9.128.11**, the engine of
Chromium **159.0.8154.34**. V8 and its DEPS inputs come from the official
Chromium lite tarball; `unpack.py` lays them out as a standalone V8 checkout.
The V8 revision is Chromium's DEPS `v8_revision`
`4593f4dc1e9b7c400645778417f394ba6d52f64b`.

The target is native Windows x64, GCC and the UCRT64 runtime. The `c159`
slot names its DLLs and directories, so it installs beside other V8
packages. Patch 027 adds GN's `component_output_suffix`, which appends
`-c159` to every component DLL.

## Build

In an MSYS2 UCRT64 shell:

```sh
cd mingw-w64-v8-c159
makepkg-mingw -s
```

`V8_BUILD_JOBS` controls parallel compilation (default 4). `abi-profile.gn`
holds the engine configuration shared by the shared and monolithic builds
and by consumers; it matches the Chromium 159 recipe's `args.gn` (no
official build, Rust enabled). Both builds use V8's cluster build with
eight files per cluster. ICU and zlib are the system libraries.

Temporal is on, as in Chromium: `temporal_capi` and its vendored crates
build with the system Rust (`x86_64-pc-windows-gnu`, patch 030). V8's
Metagen needs libclang, so the profile uses Torque's layouts
(`v8_use_metagen=false`). BoringSSL, a new V8 dependency, is a static
library inside `libv8-c159.dll` and builds without NASM (patch 029).

The MinGW toolchain and platform patches come from the c140 recipe, rebased
to this tree. Patches 020, 021 and 028 are gone: 020 and 021 served Qt's
vendored sources, and V8 15.9 has the per-queue microtask policy API
(`MicrotaskQueue::SetMicrotasksPolicy`) that patch 028 added for Electron.
Perfetto's public headers carry the same MinGW changes as the Chromium 159
port tree, because consumers compare them.

## Installed interface

* `bin/libv8-c159.dll`, `libv8_libbase-c159.dll`, `libv8_libplatform-c159.dll`
  and the tracing runtime `libv8_libperfetto-c159.dll`.
* Their import libraries and `libv8_monolith.a` under `lib/v8-c159`, built
  with the same engine feature configuration.
* `d8`, `torque`, `torque-language-server` and `mksnapshot` under
  `lib/v8-c159/bin`.
* Public headers under `include/v8-c159`, plus private and generated headers
  under `share/v8-c159/chromium-sdk`.
* `share/v8-c159/build-manifest.json`, including the slot, resolved flags,
  public/private definitions, source identities and payload checksums.
* `share/v8-c159/snapshot_blob.bin`, generated alongside the embedded snapshot
  by the same upstream `mksnapshot` invocation.
* pkg-config modules `v8-c159`, `v8_libbase-c159`, `v8_libplatform-c159`,
  `cppgc-c159` and `v8_monolith-c159`. The modules expose `sdkdir`,
  `manifest`, `d8`, `torque`, `mksnapshot` and `snapshot_blob` variables.

cppgc and heap-base implementations live in **libv8-c159.dll**. `cppgc-c159.pc`
links that real implementation. Shared consumers get Windows import
definitions; `v8_monolith-c159.pc` omits them. Automatic package stripping is
disabled so payload hashes remain valid after installation. The monolithic
module selects its separately generated non-component Perfetto header under
`share/v8-c159/static-include`.

See [the integration](INTEGRATION.md).
