# Shared system-V8 GN integration

This integration targets Chromium 160 / V8 16.0.141.27. Apply the project's
MinGW port first. The same entry point works in Chromium or Electron when the
source version and resolved engine configuration match the SDK.
The c160 base recipe already carries this GN integration. Use its
`prepare.sh` for the three consumers and skip the standalone command below. It does not
claim compatibility across different V8 revisions or ABIs.

```sh
python "${MINGW_PREFIX}/share/v8-c160/integration/apply.py" --hide-bundled /path/to/chromium
```

`apply.py` reads the version, revision and slot from the SDK manifest beside
it (`share/v8-c160/build-manifest.json`, or `--manifest`). It rejects a tree
whose `v8/include/v8-version.h` differs, and writes those values into the
installed GN fragment and into `system_v8_module`'s default.

`--hide-bundled` then deletes V8's sources and headers from the tree, keeping
only GN files and the DevTools protocol schema Blink reads. Chromium includes
`v8/include` from its source root, so packages must use it: otherwise code
compiles against the bundled headers while linking the SDK's DLL.

`apply.py` retains the bundled implementation inside the false branch and adds
`use_system_v8` (default false). It inlines the maintained GN fragment because
GN imports cannot access the caller's resolved local feature variables. Apply
to a fresh source tree; repeated application is rejected.
Bundled generator settings are evaluated only in bundled mode; system mode
uses the package's installed generators and startup snapshot.

Configure a fresh output directory with the producer's engine profile
(`abi-profile.gn`). Chromium's defaults differ for these, so set them:

```gn
v8_enable_partition_alloc = false
v8_use_metagen = false
v8_promise_internal_field_count = 1
v8_enable_javascript_promise_hooks = true
v8_embedder_data_array_size = 40
v8_enable_snapshot_native_code_counters = false
v8_enable_private_mapping_fork_optimization = true
v8_embedder_string = "-electron.27ffcd7390799f67"
v8_use_openssl = false
```

plus:

```gn
use_system_v8 = true
system_v8_runtime = "ucrt64"
# Optional; otherwise pkg-config --variable=manifest v8-c160 discovers it.
system_v8_manifest = "E:/msys64/ucrt64/share/v8-c160/build-manifest.json"
```

`gn gen` compares the exact version/revision, runtime, resolved V8/cppgc
configuration and public/private definitions. Missing SDK payloads or a
mismatch fail generation. There is no fallback to bundled V8. The manifest is
a GN regeneration dependency, so package changes invalidate the graph.

The original `v8`, `cppgc`, `cppgc_base`, `v8_heap_base`, header, platform and
base-library labels forward to installed libraries and SDK headers. The main
V8 DLL owns cppgc and heap-base; the consumer compiles neither implementation.
Matching installed generators are copied into their expected output locations.
Chromium's Perfetto runtime target uses the SDK's tracing DLL as well, so V8
event registration and browser tracing sessions share one tracing muxer. Its
other processor, IPC, JSON and public-header dependencies remain in the
consumer graph. The bundled branch keeps the original runtime target.
The gate also compares Perfetto's public headers and tracks them as GN
regeneration inputs. It ignores line endings and the SDK's specific registry
export-linkage fix; other header differences fail generation.
Blink's public headers include cppgc headers unconditionally. Bundled V8
reaches them through the source root, so in system mode `blink_headers`
re-exports `//v8:v8_headers`. The bundled graph is unchanged.
The `perfetto/test/` testonly helper target is outside this runtime ABI check.
Consumer-specific context snapshots remain consumer-generated. This profile
embeds the default V8 startup snapshot in its DLL. The
`run_mksnapshot_default` label copies the matching, real SDK startup blob;
it does not stand in for a custom consumer snapshot.

The gate compares all 150 resolved engine and ICU data flags and release definitions.
The DLL-specific `V8_TLS_USED_IN_LIBRARY` definition is normalized for the
bundled control, then explicitly provided to shared consumers. Other
differences fail generation. If the checkout restricts `exec_script`, the
installer adds only the V8 BUILD file to the existing allowlist.

This layer does not port unrelated Chromium Windows code to MinGW. The
existing project-specific toolchain and platform patches remain prerequisites.
Acceptance requires the real consumer build with bundled implementation and
header directories inaccessible, not just successful GN generation.
