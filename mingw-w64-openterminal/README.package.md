# OpenTerminal for Windows (UCRT64)

This experimental x86-64 build uses the OpenTerminal project and its fork
of Windows Terminal. Install it from the configured msys2ur-ucrt64 repository
with `pacman -S mingw-w64-ucrt-x86_64-openterminal`. Run `openterminal` in a
UCRT64 shell or `openterminal.cmd` from the UCRT64 bin directory on Windows.
Both launchers put the MinGW runtime libraries from gcc-libs on PATH.

The application opens on Windows 11. The tab strip supports Equal, Title
length and Compact widths, profile icons and individual close buttons.
The [UI tests](https://github.com/Kreijstal/openterminal/tree/809688f9bfd2576f19e7413ece72e3232ef6b5aa/phase4)
describe the interactions and layout measurements covered so far.
The results for the earlier packaged build refer to r249. This experimental
port still has visual differences from Microsoft's Windows Terminal.

## Build and verification

The host build uses MinGW on Linux and runs SDK and XAML build tools under
Wine. The UCRT64 recipe packages a checksummed release bundle so those tools
and the .NET Framework build prefix are unnecessary on the Windows machine.
Wine is only used during development. The source patch in the recipe supplies
the resource scope for a native smoke test.

The bundle keeps WindowsTerminal.exe, wt.exe, elevate-shim.exe, the Cascadia
fonts, profile icons, compiled XAML resources and matching OpenXAML runtime
together. The host has an embedded application manifest for XAML Islands.
OpenTerminal's phase3/xamlcore is installed as `Microsoft.UI.Xaml.dll` so
C++/WinRT can find the implementation by namespace when resolving WinUI
classes. Windows continues to provide Windows.UI.Xaml and Direct2D.

The package records both source revisions in `BUILD-REVISIONS.txt`. Verify
the installed application from a UCRT64 shell with

```sh
cd /ucrt64/lib/openterminal
sha256sum --check --quiet BUNDLE-MANIFEST.sha256
```

The OpenTerminal snapshot has no top-level license declaration. See
`share/licenses/openterminal/OpenTerminal-NO-LICENSE.txt` and the component
notices before redistributing this experimental package.

The separate `mingw-w64-ucrt-x86_64-conpty` package contains Microsoft's
ConPTY binaries, header and a generated MinGW import library. Installing it
is optional for OpenTerminal.
