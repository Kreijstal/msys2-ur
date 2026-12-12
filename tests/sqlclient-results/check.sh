#!/usr/bin/env bash
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
for prefix in /clang64 /ucrt64; do
  export DOTNET_ROOT=$(cygpath -am "$prefix/lib/dotnet")
  export DOTNET_ROOT_X64=$DOTNET_ROOT
  archive=$prefix/lib/dotnet/library-packs/system.data.sqlclient.4.9.1.nupkg
  echo "Testing $prefix"
  for mode in STA MTA; do
    timeout -k 10 90 "${1:-}$prefix/bin/pwsh.exe" -NoLogo -NoProfile -NonInteractive "-$mode" \
      -ExecutionPolicy Bypass -File "$(cygpath -am "$here/Run.ps1")" \
      -Archive "$(cygpath -am "$archive")" -Mode "$mode"
  done
done
