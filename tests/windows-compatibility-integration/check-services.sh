#!/usr/bin/env bash
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
for prefix in /clang64 /ucrt64; do
  app="${1:-}$prefix"
  export DOTNET_ROOT=$(cygpath -am "$prefix/lib/dotnet")
  export DOTNET_ROOT_X64=$DOTNET_ROOT
  for mode in STA MTA; do
    "$app/bin/pwsh.exe" -NoProfile -NonInteractive "-$mode" -ExecutionPolicy Bypass \
      -File "$(cygpath -am "$here/ServiceProvider.ps1")" -Mode "$mode" |
      /usr/bin/python3 -c '
import hashlib, json, pathlib, sys, zipfile
prefix = pathlib.Path(sys.argv[1])
record = json.load(sys.stdin)
if record["directQueries"] != 8:
    raise ValueError("Incomplete direct association checks")
app = pathlib.Path(sys.argv[2])
closure = json.loads((app / "share/doc/powershell/license-closure.json").read_text())
archives = closure["source_nuget_archives"]
if len(record["hashes"]) != 3:
    raise ValueError("Expected three runtime assemblies")
for name, digest in record["hashes"].items():
    matches = []
    for package, metadata in archives.items():
        if not package.lower().startswith(name.lower() + "."):
            continue
        path = prefix / "lib/dotnet/library-packs" / package
        if hashlib.sha256(path.read_bytes()).hexdigest() != metadata["sha256"]:
            raise ValueError(f"Changed source archive {package}")
        with zipfile.ZipFile(path) as source:
            for entry in source.namelist():
                if entry.endswith("/" + name + ".dll") and hashlib.sha256(source.read(entry)).hexdigest().upper() == digest:
                    matches.append(package)
    if not matches:
        raise ValueError(f"No matching source assembly for {name}")
record["prefix"] = prefix.name
print(json.dumps(record))
' "$prefix" "$app"
  done
done
