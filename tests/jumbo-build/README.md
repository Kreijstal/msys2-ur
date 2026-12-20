# MinGW jumbo build checks

The Qt recipes use the approach from [MSYS2 PR #32123](https://github.com/msys2/MINGW-packages/pull/32123): Release builds, jumbo merge limit 50 for GCC and 20 for Clang, and Ninja parallelism capped at the CPU count. Existing PCH settings are retained. The final upstream change did not retain the ccache experiment.

Set `QTWEBENGINE_JUMBO=0` to disable Qt jumbo merging, or set a positive merge count. Build and install `qt6-webengine-thirdparty` first with the same setting as `qt6-webengine`. Its recorded build profile prevents consuming objects from a different Qt version, build type, or jumbo layout. `makepkg --repackage` preserves the recorded profile. `NINJAFLAGS` and `CMAKE_BUILD_PARALLEL_LEVEL` overrides remain available; use fewer workers on memory-constrained hosts.

The Chromium 159 fork activates existing jumbo templates for content/browser, extensions/browser, net, services/network, Blink core and Blink platform. MinGW defaults to merging 50 files with GCC and 20 with Clang. Other platforms retain the previous disabled default; `use_jumbo_build=false` disables merging explicitly. The UCRT64 browser and base recipes select GCC's limit 50. Build/install the updated base package first: the browser takes its integration patches from that package.

To check the shared base against a prepared UCRT64 browser tree, install
`chromium-base-c159` 159.0.8154.34-6 or later and run GN for both builds.
Use the same Chromium source directory name and merge limit in each build.
With the SDK built, generate just the browser's base jumbo files and compare
the two output directories.

```sh
ninja -C "$browser_out" gen/base/base_jumbo_1.cc
python3 -B tests/jumbo-build/check_base_jumbo.py "$base_out" "$browser_out"
```

The merge action writes all of the base units together. The check compares
their bytes and verifies separate SDK compile steps for the heap profiler,
single-thread task runner and Windows thread metrics. If a browser-only
include appears, check the installed SDK's integration patch and rerun
the browser's `prepare()` with the updated package. The browser build still
runs the full SDK manifest check.

Run the small compiler fixture against the patched fork:

```sh
python3 tests/jumbo-build/check_jumbo.py --chromium /path/to/chromium --out /tmp/jumbo-fixture
python3 tests/jumbo-build/test_qt_profiles.py
python3 tests/jumbo-build/check_qt_gn_patches.py --qt-source /path/to/qtwebengine-everywhere-src-6.11.2 --out /tmp/qt-gn-patches
python3 mingw-w64-qt6-webengine/test_qt_repair_webengine_ninja.py
python3 mingw-w64-qt6-webengine/test_qt_sanitize_webengine_ninja.py
```

`check_jumbo.py` copies the fork's actual GN template and merge script into an isolated fixture, generates and compiles merged units, keeps a deliberately colliding source separate, links, and runs a result check. It covers GCC/Clang defaults, an explicit limit, disabling jumbo, and non-MinGW defaults. The Clang case tests GN selection with the host compiler; it is not a Clang Chromium build. `test_qt_profiles.py` executes recipe setup with a captured CMake call and checks mismatches and repackaging. Neither is a full Qt or Chromium build or a timing benchmark.

The Qt collision patch is adapted from upstream commit `445675b045ac9d3de8fc75cb22e01df0525a4891`. Its bundled-V8 hunks are omitted because these recipes use a separate shared V8 package. Both copies apply exactly to the pinned Qt 6.11.2 source. The ordered GN patch chain also passes with the recipes’ actual GNU patch defaults; the older content patch requires its existing fuzzy context matching. `check_qt_gn_patches.py` checks only these six GN files and requires `filterdiff` from patchutils. A fresh full Qt build remains unverified.

To inspect real generated Chromium graphs, run GN once without jumbo and once with it, then use:

```sh
python3 tests/jumbo-build/check_generated_jumbo.py --baseline-out /path/to/out-no-jumbo --out /path/to/out-jumbo --exclusions tests/jumbo-build/results/chromium-native-graph.json --result /tmp/jumbo-graph.json
```

This invokes Ninja only for generated jumbo input files, checks every configured exclusion, and compares C++ compile-unit counts. It does not compile or link a browser. Use native Windows Python and Ninja for Windows GN output directories.

Validation on 2026-12-11 used Chromium 159.0.8154.34 and MinGW GCC 16.2.0. Native Windows GN generated 36,166 targets from 4,998 files. The six target graphs changed as follows:

| Target | Original C++ units | Jumbo + separate units |
| --- | ---: | ---: |
| content/browser | 1,095 | 47 |
| extensions/browser | 273 | 16 |
| net | 602 | 46 |
| services/network | 145 | 5 |
| Blink core | 2,512 | 69 |
| Blink platform | 597 | 23 |
| Total | 5,224 | 206 |

All 107 merged units pass GCC syntax checks using the existing browser build's per-target flags and generated headers, with `-O0 -fsyntax-only`. Identical successful units reuse their previous compiler result; changed units are checked again. The native Windows checks and Linux MinGW cross checks use GCC 16.2.0; cross checks use copied native Windows headers. The 99 excluded sources retain separate compile edges. See `results/chromium-native-graph.json` and `results/chromium-compiler.json` for counts, exclusions, input hashes, and scope. This is a reduction in compiler invocations, not a measured wall-clock speed-up. Full browser linking/runtime and a fresh complete Qt build remain untested.
