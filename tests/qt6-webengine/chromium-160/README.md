# Qt WebEngine on the shared Chromium 160 sources

The port uses the same Chromium 160.0.8195.45 archive, MinGW patches and
V8 profile as [Chromium and Electron](../../chromium-160/README.md).
The [Qt frontend](https://github.com/qt/qtwebengine/tree/282bb323d15c8bc6e9518421e365bfbede10b45b)
originally targets Chromium 146.0.7680.216. The frontend and
[Qt's Chromium integration sources](https://github.com/qt/qtwebengine-chromium/tree/754ecd3c2f40827877b32c56d1dab2432059397b)
are independent inputs. Only the Qt additions from the 152 branch
are imported. The process does not use a Qt
Chromium tarball or the old Qt third-party object package.

The [recipe](PKGBUILD) downloads the frontend, 49 pinned integration files
and the Chromium source archive used by the other products. It links
against the [shared engine DLL](../../../mingw-w64-chromium-engine-c160/PKGBUILD), which
already contains what Qt changes in Chromium's engine. The engine package
supplies those source changes as `application.patch`, so that Qt compiles
against the same headers. The remaining patches cover:

* `0001-adapt-core-apis.patch`: Qt's own code
* `0003-chromium-qtcore.patch`: the parts of `chrome/`, `qtwebengine/` and
  the sandbox launcher that Qt compiles for itself
* `0004-qt-cmake.patch`: the build system and the final links

Qt supplies a small replacement for Chromium's Profile class. The
development snapshot keeps Qt's own module version. The Chromium metadata
in the patched frontend reports 160.0.8195.45.

## Build

Install the V8, Chromium base and engine packages for c160, then run
`MINGW_ARCH=ucrt64 makepkg-mingw -s`. Set `NINJAFLAGS` to choose the number
of jobs. Compiling took about 35 minutes with six jobs on eight cores.

Run `bash test_staging.sh` in the same directory to check the package
layout without compiling Chromium. The test uses CMake and Ninja, stages
files under a path containing spaces and verifies that the helper lands
beside the Qt DLLs in `ucrt64/bin`. It also checks the dictionary tool's
location and rejects a staged `Qt6WebEngineCore.debug`.

In the commands below `$q` is this directory, `$QT_SRC` is `src/qt`,
`$QT_WORK` is `src` and `$QT_BUILD_DIR` is `src/qt-build`.

To repeat the configuration on a prepared tree run
`bash "$q/configure.sh" "$QT_SRC" "$QT_WORK"`. This invokes CMake, generates
the GN graph, checks SDK inputs and compiles the public WebEngineCore API
translation units using the CMake compile commands. The generator test
covers moc, the extension schema, Mojo interfaces and resource packs.
Qt's Vulkan compositor needs Chromium's Vulkan format conversion code
even when ANGLE already has a Vulkan backend. The test checks both
`gpu/vulkan/buildflags.h` and `ui/gl/buildflags.h` for Vulkan support and
verifies that the build enables Win32 Vulkan handles.

### Dictionary converter

The converter needs QtCore, Chromium base and Hunspell. Its CMake target
can build before the WebEngine DLL. Run this in the UCRT64 shell after
configuration, while no other Ninja job is using the same build directory.

```sh
ninja -C "$QT_BUILD_DIR" -j2 qwebengine_convert_dict
(source "$q/PKGBUILD"
 _test_dictionary "$QT_BUILD_DIR/share/qt6/bin/qwebengine_convert_dict.exe")
```

The test copies just the executable to a temporary directory, checks
the shared base and internationalization imports, then converts a UTF-8
word list with a suffix rule. Hunspell verifies the words and affixes
before the test checks the binary dictionary signature.

### Clipboard and extensions

On Windows, Chromium's native clipboard owns `Clipboard::Create`. The
engine DLL contains it, and the graph check rejects Qt's second clipboard
implementation before it can introduce a duplicate symbol at link time.

The Windows port uses Chromium's font enumeration and drag data provider.
Qt supplies `CreateWebContentsView` so embedded pages get a Qt view.
Qt also implements Chromium 160's three-argument Vulkan factory. It uses
the Qt offscreen implementation for hardware rendering and Chromium's
Win32 implementation when the caller requests SwiftShader. The
`--qt-factories` check verifies the symbols and partially links the
competing objects before the full DLL build.

Qt registers the Chromium 160 identity preferences through
`IdentityManager::RegisterProfilePrefs`. Network callbacks use the
content network tracker without the Chrome metrics timer. Qt profiles
do not use Chrome's desktop account sign-in, enterprise policies or
remote WebRTC diagnostic logging. The `--qt-services` check partially
links 15 objects and verifies the service definitions and dependencies.
If a client requests a diagnostic upload, Qt reports that the uploader
is unavailable and completes the request without sending logs.

Push messaging is off by default. A regular profile can opt in through
`QWebEngineProfile::setPushServiceEnabled(true)`. The driver uses Chromium's
Windows DPAPI key provider with that profile's preferences. It leaves an
unreadable key untouched. Changing profile storage or switching to private
browsing stops the old messaging services before Qt replaces their store.

Qt notification permission governs delivery. The service rechecks it when
a queued message reaches the worker. Qt has no Chrome Safe Browsing
revocation service or silent push budget. When a worker must show a
notification, only a visible page in the same profile and origin counts
as an alternative. The `--qt-push` test checks the Windows objects and
the graph test requires the key provider on the final DLL link command.

Qt's print view manager passes its own job manager into Chromium.
The Qt worker uses the complete document supplied by the print view.
Qt Widgets sends the resulting PDF to its own QPrinter worker. Qt
provides the application locale for print settings and skips Chrome's
PDF-to-EMF converter and printer service. The `--qt-printing` check
links seven objects. The profile test exercises the memory and file
forms of `printToPdf` with the installed application.

The GN template depends on Chromium's URL constants, security
interstitials, WebUI and extension targets. The shared graph check
requires the original sources or objects and rejects a second copy
in `qtwebengine_sources`. The final CMake link uses `--whole-archive`,
so it cannot discard duplicate archive members.

Chromium supplies the WebRTC logging Mojo interface for both Qt's
browser and renderer. The Qt 152 copy declares the same C++ symbols.
Both the source recipe and the Git export omit that older schema.
The checks require Chromium's generated header and both binding objects.

The extension checks require Qt's API and permission tables and Chrome's
renderer bindings resource pack. Qt includes the pack for the WebRTC
desktop capture binding. Qt manages local unpacked extensions. An attempt
to use Chrome's CRX update service returns `INSTALL_NOT_ENABLED` and queues
cleanup of the updater's temporary directory.

Qt registers three functions for tab updates, resources and desktop
capture. Chrome's registry contributes the 14 enterprise hardware and
WebRTC logging functions implemented in this build. The shared manifest
handlers still use the omnibox, side panel and sidebar types. Chrome's
desktop tab and window schemas stay out of Qt. WebRTC logging requests
that require a Chrome tab ID or a remote upload return an error.
The `--qt-extensions` test checks the generated names against the linked
implementations. Chromium and Electron keep their own full registries.

Qt maps a Chromium split-view request to a foreground tab. DevTools
attributes links to the originating frame or a worker in the same profile.
An unresolved target gets an opaque origin.

The bundled inspector uses the existing Qt frontend binding and a new
receiver for each document. The WebUI checks that its weak reference still
points to an attached, trusted local inspector. Save As uses Qt's file
picker. New workspace grants require a confirmation UI and are denied
until Qt provides one. The inspector reports Chrome account services,
sync and surveys as unavailable. Chrome flags, restart, ADB discovery
and DevTools extension integration are disabled for the Qt build.

The Qt build uses Qt's accessibility nodes, managers and inspection
factories. Chromium still provides the Blink and platform entry points.
The accessibility page lists web contents in its own browser context.
There are no Chrome browser windows in the embedder. Spelling metrics
use Qt's regular-profile check.

The Windows spellcheck host needs Chromium's `SpellingRequest` when
both the browser spellchecker and spelling service are compiled. The GN
template follows the same condition as the host. The remote spelling
preference stays off by default. The `--qt-spellcheck` test links the
seven host and dictionary objects together.

On Windows, Qt checks each native window when listing sources, when
the user selects a window and before the stream starts. A missing window
or an unsuccessful display affinity query blocks that window. Screens
and native picker sessions use separate identifiers. Run `check_capture.py`
on an interactive Windows desktop. From SSH, pass `--compile-only`, then
run `"$QT_OUT/private-check/check_capture.exe"` on the desktop.

`response_files.py` exports the MinGW link inputs for the core and
dictionary converter and compares the Ninja input sets with the original
GN targets. It converts MSVC library flags such as `-luser32.lib` to
`-luser32` because CMake calls MinGW directly. The dry run checks
dependency ordering without linking. The
[media probes](../../chromium-160/README.md#reproduce-the-checks) exercise
the exported system libraries with the actual linker.
`check_objects.py` compiles selected private sources covering cookie policy,
profiles, the renderer, script injection, touch selection, frame metadata,
printing, content settings and both WebChannel endpoints. It uses
the GN compile commands, asks GCC for dependencies, and builds missing
generated headers with Ninja. Logs and objects go in `$QT_OUT/private-check`
so the check cannot satisfy an ordinary build with a stale object.
Pass one or more source basenames such as `web_channel_ipc_transport_host`
after the output directory to narrow the check. For a Chromium source
in a jumbo group, the test verifies the merge inputs and compiles the
individual file with that group's flags. The ordinary build must still
check for conflicts within the merged translation units.

`check_pump.py` extracts the message pump from the patched Qt source and
compiles it with Qt's scheduler and the GN target's flags. It posts work from
the UI and worker threads, runs a nested loop with a delayed quit, drains
pending work and checks shutdown with a timer still queued. Run this with
the UCRT64 Python and compiler after CMake generates the Qt headers.

## Test a real Qt application

Configuration compiles `profile.cpp` as a consumer of the generated
WebEngineCore and Widgets headers. The recipe check links it to the import
libraries from that same build. Both steps avoid a dependency on an
installed Qt WebEngine. The separate MSYS2 Qt PDF package and the optional
WebEngineDriver are excluded, matching the existing WebEngine package.
WebEngine keeps printing and PDF viewing enabled.

Run the application in a non-elevated Windows desktop session. The test
requires Chromium 160.0.8195.45, uses the new helper and resource packs,
and creates its own HTTP server on loopback. It checks network cookie
allow, block and filter removal, isolation across private profiles,
notification permission persistence and reset, find results, consecutive
PDF jobs to memory and disk and WebChannel in two JavaScript worlds.
The push test enables and disables the service twice. A local service
worker queries the empty subscription list without subscribing to a push
server. It checks that a second profile retains its own settings.
It attaches the bundled inspector twice and requests preferences from
each document. The c160 test also checks the HTTP service rejection
callbacks, the file picker's suggested name, an actual save and a
canceled overwrite. The older control only checks the attachments.
It also runs the [AV1 encode/decode test](../../v8-chromium/browser.html)
used by Chromium and Electron and checks the decoded pixel.
Use the repository copy of the script. It uses UCRT64 Python
and [the DLL audit](../../v8-chromium/check_modules.py) to check the
application and media page's renderer against the installed c160 SDK.

```sh
bash "$q/check_profile.sh" --compile "$QT_BUILD_DIR"
bash "$q/check_profile.sh" --link "$QT_BUILD_DIR"
# Test the CMake build before installation.
bash "$q/check_profile.sh" --run "$QT_BUILD_DIR"
# After installing the candidate, use the packaged DLLs, resources,
# QtWebEngineProcess and access permissions from the UCRT64 prefix.
bash "$q/check_profile.sh" --installed "$QT_BUILD_DIR"
```

For a control, pass an existing scratch directory. This uses the
installed engine and prints its Chromium version without requiring 160.

```sh
bash "$q/check_profile.sh" --control "$scratch"
# On Linux with Xvfb
xvfb-run -a bash "$q/check_profile.sh" --control "$scratch"
```

`run-engineprobe.sh` tests what depends most on the engine DLL: mouse,
keyboard and touch input, custom URL schemes, the PDF viewer and WebGL.

```sh
bash "$q/run-engineprobe.sh" "$scratch"
```

## Release criteria still open

* Test extensions, Bluetooth permissions and subframe rejection on Windows.
* Check the native color chooser, drag operations, programmatic filesystem
  access and profile resets. Test navigation while printing and renderer
  disconnection.
