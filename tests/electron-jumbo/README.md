# Electron jumbo builds

The Electron 38.5.0 recipe builds its own patched Chromium 140.0.7339.249 tree (the .207 source archive plus the upstream delta and Electron's patch queue). Chromium 159's fork changes do not flow into it.

`0203-chromium-jumbo.patch` converts the six large Chromium targets—content/browser, extensions/browser, net, services/network, Blink core and Blink platform—to the port's existing jumbo templates. The UCRT64 recipe selects GCC's merge limit 50. Electron and Node's own targets retain their existing layouts. The separately built base SDK is excluded from merging to preserve its validated configuration.

Ninja defaults to one job per CPU, and `NINJAFLAGS` overrides are honored. Set a lower value such as `NINJAFLAGS='-j2'` on hosts with less memory; large GCC jumbo units can use several GiB each.

Run the recipe argument check with:

```sh
python3 tests/electron-jumbo/test_recipe.py
bash -n tests/previous-recipes/mingw-w64-electron/PKGBUILD
```

The argument check executes the actual recipe build function with captured GN, SDK gate and Ninja calls. It checks the default job count, a job/load override, generated jumbo and ANGLE settings, local source checksums and the Node executable environment. For native WebGL validation, follow the [shared SwiftShader checks](../v8-chromium/README.md#shared-software-webgl-in-electron-and-chromium).

To replay the affected GN patches from pristine source archives (requires Git, GNU patch and `filterdiff` from patchutils):

```sh
python3 tests/electron-jumbo/check_gn_patches.py --chromium-source /path/to/chromium-140.0.7339.207 --electron-source /path/to/electron-38.5.0 --out /tmp/electron-gn-replay
```

Validation on 2026-12-11:

| Chromium target | Original C++ units | Jumbo + separate units |
| --- | ---: | ---: |
| content/browser | 1,143 | 56 |
| extensions/browser | 243 | 16 |
| net | 551 | 43 |
| services/network | 138 | 5 |
| Blink core | 2,391 | 82 |
| Blink platform | 609 | 31 |
| Total | 5,075 | 233 |

Native Windows GN generated 26,224 targets from 3,896 files. The graph check verifies all 129 exclusions stay separate and are absent from the 104 merged input files. Validation preserves the recipe's source-directory basename and sibling output directory because grouping hashes relative source paths. No extra C or Objective-C jumbo units were generated.

All 104 merged units pass MinGW GCC 16.2.0 syntax checks (`-O0 -fsyntax-only`) with the original per-target Electron flags and existing generated headers. Cross checks run on Linux with the exact native Windows headers copied from the build. Successful unchanged checks are reused by merged-input/command hash; changed units are compiled again. One merged networking unit also compiles to an actual native Windows Release COFF object with the original `-O2` flags.

The ordered GN patch replay starts at pristine Chromium .207, applies the .249 delta, Electron's Chromium patch queue using Git, then the MinGW patches affecting those six targets. Its six resulting files match the compiler-tested source.

The December 11 results under `results/` cover the jumbo compilation checks. They do not measure wall-clock savings.
