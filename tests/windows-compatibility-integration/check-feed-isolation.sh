#!/usr/bin/env bash
# Run with the ten source packages already installed to test duplicate versions.
set -euo pipefail
recipe=$(cd "$(dirname "$0")/../../mingw-w64-dotnet-windows-configuration" && pwd)
installed=$MINGW_PREFIX/lib/dotnet/library-packs
mkdir "${1:?usage: check-feed-isolation.sh NEW_OUTPUT}"
cd "$1"
mkdir feed prepared
export DOTNET_ROOT=$(cygpath -am "$MINGW_PREFIX/lib/dotnet")
export DOTNET_CLI_HOME=$(cygpath -am home) DOTNET_CLI_TELEMETRY_OPTOUT=1 MSBuildEnableWorkloadResolver=false
/usr/bin/python3 - "$recipe" "$installed" <<'PY'
import json, shutil, subprocess, sys
import xml.etree.ElementTree as E
from pathlib import Path

recipe, installed_feed = map(Path, sys.argv[1:])
libraries = json.loads((recipe / 'libraries.json').read_text())
output = Path.cwd() / 'prepared'
for lib in libraries:
    filename = (lib['id'] + '.' + lib['version'] + '.nupkg').lower()
    shutil.copy(installed_feed / filename, 'feed')

# Run the two configuration writers without rebuilding upstream C# sources.
prepare = (recipe / 'prepare.py').read_text()
exec(prepare[prepare.index('def native(path):'):])
native_feed = native(Path('feed'))
consumer = (recipe / 'check.sh').read_text().split("<<'PY'\n", 1)[1].split('\nPY\n', 1)[0]
sys.argv = ['-', str(recipe / 'libraries.json'), 'check.csproj', native_feed, native(installed_feed)]
exec(consumer)
sys.argv[3] = native(installed_feed)
Path('prepared/consumer').mkdir()
sys.argv[2] = 'prepared/consumer/installed.csproj'
exec(consumer)
installed = E.parse('prepared/consumer/NuGet.config')
assert len(installed.findall('./packageSources/add')) == 1
assert installed.find('packageSourceMapping') is None
PY

for config in prepared/NuGet.config NuGet.config; do
  kind=$(dirname "$config")
  if [[ $kind == . ]]; then kind=consumer; fi
  export NUGET_PACKAGES=$(cygpath -am "cache-$kind")
  restore() {
    "$DOTNET_ROOT/dotnet.exe" restore check.csproj --force --configfile "$config" -v:minimal
  }
  mv feed/system.serviceprocess.servicecontroller.8.0.1.nupkg .
  if restore > "$kind.log" 2>&1; then
    echo "$config restored a missing local package from the installed feed" >&2
    exit 1
  fi
  grep -i 'NU1101.*System.ServiceProcess.ServiceController.*installed-source-built' "$kind.log"
  mv system.serviceprocess.servicecontroller.8.0.1.nupkg feed/
  restore
  echo "PASS $config requires the private package and permits installed ProtectedData"
done
