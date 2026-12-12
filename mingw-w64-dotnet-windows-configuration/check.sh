#!/usr/bin/env bash
# Run in CLANG64 or UCRT64. The default source is the installed package feed.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
out=${1:?usage: check.sh NEW_OUTPUT_DIRECTORY [FEED]}
feed=${2:-${MINGW_PREFIX}/lib/dotnet/library-packs}
mkdir "$out"
out=$(cd "$out" && pwd)
feed=$(cd "$feed" && pwd)
cp "$here/check.cs" "$out/Program.cs"
cp "$here/libraries.json" "$out/libraries.json"
${MINGW_PREFIX}/bin/clang.exe -std=c11 -Wall -Wextra -Werror "$(cygpath -m "$here/perf-provider-probe.c")" -o "$(cygpath -m "$out/perf-provider-probe.exe")" -ladvapi32 -lpsapi
timeout 60 "$out/perf-provider-probe.exe" > "$out/perf-provider-baseline.txt"
/usr/bin/python3 - "$here/libraries.json" "$out/check.csproj" "$(cygpath -am "$feed")" "$(cygpath -am "$MINGW_PREFIX/lib/dotnet/library-packs")" <<'PY'
import json,sys,xml.etree.ElementTree as E
p=E.Element('Project',Sdk='Microsoft.NET.Sdk');props=E.SubElement(p,'PropertyGroup')
for k,v in {'TargetFramework':'net8.0','OutputType':'Exe','UseAppHost':'false','EnableNETAnalyzers':'false','NuGetAudit':'false','NoWarn':'SYSLIB0003'}.items():E.SubElement(props,k).text=v
items=E.SubElement(p,'ItemGroup')
for lib in json.load(open(sys.argv[1])):E.SubElement(items,'PackageReference',Include=lib['id'],Version='['+lib['version']+']')
E.indent(p);E.ElementTree(p).write(sys.argv[2],encoding='utf-8',xml_declaration=True)
from pathlib import Path
config = E.Element('configuration')
sources = E.SubElement(config, 'packageSources')
E.SubElement(sources, 'clear')
E.SubElement(sources, 'add', key='source-built', value=sys.argv[3])
if sys.argv[3].casefold() != sys.argv[4].casefold():
    E.SubElement(sources, 'add', key='installed-source-built', value=sys.argv[4])
    mapping = E.SubElement(config, 'packageSourceMapping')
    local = E.SubElement(mapping, 'packageSource', key='source-built')
    for package in items:
        E.SubElement(local, 'package', pattern=package.attrib['Include'])
    external = E.SubElement(mapping, 'packageSource', key='installed-source-built')
    E.SubElement(external, 'package', pattern='System.Security.Cryptography.ProtectedData')
E.indent(config)
E.ElementTree(config).write(Path(sys.argv[2]).with_name('NuGet.config'), encoding='utf-8')
PY
export DOTNET_ROOT=$(cygpath -m ${MINGW_PREFIX}/lib/dotnet)
export DOTNET_ROOT_X64=$DOTNET_ROOT DOTNET_CLI_TELEMETRY_OPTOUT=1 MSBuildEnableWorkloadResolver=false
export DOTNET_CLI_HOME=$(cygpath -m "$out/cli-home") NUGET_PACKAGES=$(cygpath -m "$out/empty-packages")
${MINGW_PREFIX}/lib/dotnet/dotnet.exe build "$(cygpath -m "$out/check.csproj")" -c Release --configfile "$(cygpath -m "$out/NuGet.config")" -p:UseSharedCompilation=false -v:minimal
cd "$out"
status=0
timeout 120 ${MINGW_PREFIX}/lib/dotnet/dotnet.exe "$(cygpath -m "$out/bin/Release/net8.0/check.dll")" || status=$?
timeout 60 ${MINGW_PREFIX}/lib/dotnet/dotnet.exe "$(cygpath -m "$out/bin/Release/net8.0/check.dll")" --performance-check "$(cygpath -m "$out/perf-provider-baseline.txt")" || status=$?
exit "$status"
