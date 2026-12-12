#!/usr/bin/env bash
# Run in MSYS2 against extracted pacman transactions, without development tools.
set -euo pipefail
root=$(cd "${1:?usage: check-runtime-only.sh EXTRACT_ROOT NEW_OUTPUT}" && pwd)
mkdir "${2:?missing new output directory}"
out=$(cd "$2" && pwd)
cd "$out"
unset DOTNET_ROOT DOTNET_ROOT_X64 DOTNET_HOST_PATH PSModulePath MINGW_PREFIX
export PATH=/c/Windows/System32:/c/Windows
export POWERSHELL_TELEMETRY_OPTOUT=1 DOTNET_CLI_TELEMETRY_OPTOUT=1
for env in clang64 ucrt64; do
  prefix=$root/$env
  checks=$prefix/share/doc/powershell/checks
  test ! -d "$prefix/lib/dotnet/library-packs"
  # WindowsDesktop includes SDK targets even without a runnable SDK.
  for tool in "$prefix"/lib/dotnet/sdk/*/{dotnet.dll,MSBuild.dll,Roslyn/bincore/csc.dll}; do
    test ! -f "$tool"
  done
  echo "Testing $env"
  host=("$prefix/bin/pwsh.exe" -NoLogo -NoProfile -NonInteractive -ExecutionPolicy Bypass)
  /usr/bin/timeout 60 "${host[@]}" -Command '
    $ErrorActionPreference = "Stop"
    $prefix = [IO.Path]::GetFullPath((Join-Path $PSHOME "../../.."))
    if ([IO.Path]::GetFullPath($env:DOTNET_ROOT) -ne (Join-Path $prefix "lib/dotnet")) { throw "Foreign runtime" }
    if (![object].Assembly.Location.StartsWith(($env:DOTNET_ROOT + "\"), [StringComparison]::OrdinalIgnoreCase)) { throw "Foreign CoreLib" }
    "PASS runtime $([object].Assembly.Location)"
  '
  for name in Smoke CimWmiSmoke ChildSmoke ServicedAssetsSmoke DesktopSmoke GallerySmoke; do
    if [[ $name == DesktopSmoke && $env == ucrt64 ]]; then continue; fi
    args=()
    if [[ $name == GallerySmoke ]]; then args=(-Output "$(/usr/bin/cygpath -am "$out/$env-gallery")"); fi
    /usr/bin/timeout 180 "${host[@]}" -STA -File "$(/usr/bin/cygpath -am "$checks/$name.ps1")" "${args[@]}"
  done
  /usr/bin/timeout 180 "${host[@]}" -MTA -File "$(/usr/bin/cygpath -am "$checks/CimWmiSmoke.ps1")"
done
