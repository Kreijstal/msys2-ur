# MinGW jumbo build checks

The Chromium 159 recipes named below were replaced by the 160 ones on
2026-12-30, the Qt WebEngine 6.11.2 ones removed on 2026-12-31. Both remain in the Git history. The results are kept for reference.

The Chromium 159 fork activates existing jumbo templates for content/browser, extensions/browser, net, services/network, Blink core and Blink platform. MinGW defaults to merging 50 files with GCC and 20 with Clang. Other platforms retain the previous disabled default; `use_jumbo_build=false` disables merging explicitly. The UCRT64 browser and base recipes select GCC's limit 50. Build/install the updated base package first: the browser takes its integration patches from that package.

To check the shared base against a prepared UCRT64 browser tree, install
`chromium-base-c159` 159.0.8154.34-10 or later and run GN for both builds.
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

On MinGW GCC the merged Blink core and content/browser targets share
Chromium's link pool. GN sets its depth from the available memory, with
`concurrent_links` available as an override. On the 16 GiB test VM the
depth was one. A single GCC process used over 8 GiB while compiling a
browser group. Other targets continue to use normal Ninja parallelism.
Keep `NINJAFLAGS` within the host's limits for those targets as well.

Run the small compiler fixture against the patched fork:

```sh
python3 tests/jumbo-build/check_jumbo.py --chromium /path/to/chromium --out /tmp/jumbo-fixture
python3 -B tests/jumbo-build/test_generated_jumbo.py
```

`check_jumbo.py` copies the fork's actual GN template and merge script into an isolated fixture, generates and compiles merged units, keeps a deliberately colliding source separate, links, and runs a result check. It covers GCC/Clang defaults, an explicit limit, disabling jumbo, and non-MinGW defaults. The Clang case tests GN selection with the host compiler; it is not a Clang Chromium build. It is not a full Chromium build or a timing benchmark.

Generate the two Chromium graphs with the source directory named
`chromium-159.0.8154.34` and both output directories next to it. Run GN
once with jumbo disabled and once with it enabled. Then run the graph check.

```sh
python3 tests/jumbo-build/check_generated_jumbo.py --baseline-out /path/to/out-no-jumbo --out /path/to/out-jumbo --exclusions tests/jumbo-build/results/chromium-native-graph.json --result /tmp/jumbo-graph.json
```

This invokes Ninja only for generated jumbo input files. It checks every
configured exclusion and verifies that the merged and separate inputs
cover the baseline exactly, including duplicates. Use native Windows Python
and Ninja for Windows GN output directories. If you copy the script out of
the repository, pass `--recipe /path/to/mingw-w64-chromium/PKGBUILD`.

The merge script hashes the relative paths of its inputs. Changing the
source directory from `../src/` to `../chromium-159.0.8154.34/` changed
all 107 groups in the December 11 test, even though the lists of source
files were identical. The graph check now rejects the former layout.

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

The December 11 run used `../src/`. All 107 groups in that layout passed
GCC 16.2.0 with `-O0 -fsyntax-only`. The 99 excluded sources retained
separate compile steps. The historical results in
`results/chromium-native-graph.json` and `results/chromium-compiler.json`
record the counts, exclusions and input hashes for that run. Those checks
did not measure build time or test browser linking and runtime.

On December 20 the same counts were verified with the package paths,
using the Windows Ninja graphs and the fork's merge script. MinGW GCC
16.2.0 compiled the 13 net groups on Windows. The other 94 groups passed
`-O2 -fsyntax-only` with the Linux MinGW cross compiler, using the Windows
build's target flags and headers. Both previously failing Blink platform
groups also compiled to objects on Windows.

On December 21 all 107 groups compiled to objects on Windows, including
the five that initially exhausted memory at six parallel jobs. The
generated includes matched the December 20 package checks for every
group. The updated Windows graph kept all of those includes and assigned
the two largest targets to the memory-limited pool. Browser linking and
runtime require a full build.
