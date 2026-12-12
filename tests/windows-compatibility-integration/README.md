# Windows compatibility integration and runtime selection

The cross-library consumer restores Microsoft.Windows.Compatibility 8.0.31 and
PowerShell's SqlClient 4.9.1 selection from the installed source feed. Its
69 assertions exercise a document pipeline across 13 dependencies: convention
composition, custom reflection, CodeDom, codepages, Atom syndication, signed XML,
GDI+ PNG, compressed OPC packaging, CMS encryption, current-user DPAPI,
configuration save/reopen and cache callbacks. It checks Unicode/newlines,
wrong-entropy rejection and signed-content tampering with temporary owned data.

The fixture loads all 35 direct assemblies and records those plus the transitive
Windows.Extensions assembly. A source ownership check compares the restored
40 archives and 67 consumer DLLs with installed source packages, then verifies
the actual runtime-loaded DLL hashes in standalone and PowerShell STA/MTA modes.
The runtime's inbox CodePages implementation is checked against the installed
8.0.31 source-payload manifest. No provider/server connection is attempted.

```sh
MINGW_PREFIX=/clang64 bash tests/windows-compatibility-integration/check.sh NEW_OUTPUT
MINGW_PREFIX=/ucrt64 bash tests/windows-compatibility-integration/check.sh NEW_OUTPUT
```

PowerShell24 CLANG64 passed the document workflow while loading nine older
desktop-framework assemblies. Eight are direct metapackage dependencies;
Windows.Extensions is transitive. The standalone source consumer selected the
serviced packages. The baseline records the loaded paths and hashes rather than
treating successful operations as proof of correct assembly selection.

The correction stamps the nine rebuilt implementations with file version
8.0.31.0 while preserving assembly version 8.0.0.0, signing identities and NuGet
versions. PowerShell staging extracts the exact source package bytes, inspects
their actual PE versions and keeps their runtime entries explicit despite
desktop asset pruning. The payload auditor independently reconstructs the
allowed manifest changes from the original console output. A shipping smoke
requires the nine assemblies to load from the app directory with matching hashes.
EventLog's rebuilt message companion is included; its custom Win32 resource has
no VERSIONINFO and the manifest preserves that absence.

Both source library recipes pass clean builds and their native/API checks in
both environments. All thirty resulting native packages were audited and
installed before PowerShell25's clean builds. Both PowerShell packages pass
their complete shipping checks, including source CIM/WMI, gallery modules,
native children and CLANG64 desktop rendering. Fresh installed consumers pass
all six 69-assertion runs and verify all 36 loaded identities with zero desktop
selection divergences. Existing compiler/deprecation/layout warnings are retained
in the logs; compiler invocations report zero errors.

Final package and installed integration evidence is recorded in
[results](results-20261109.json), with the
[satellite builds](windows-libraries-results-20261109.json) and
[configuration builds](windows-configuration-results-20261109.json),
[compiler summaries](compiler-results-20261109.json),
[source lock validation](source-lock-results-20261109.json) and
[temporary cleanup](cleanup-20261109.json).

Diagnostics retain the initial fixture compile-glob mistake, explicit XML
newline preservation, the real CLANG64 MSBuild resource-path failure and its
focused normalized-path rebuild. The final fixture compiles only Program.cs;
the configuration adapter normalizes pinned source paths without excluding
source files. Baseline fixture/checker snapshots are hash-bound separately.

The workflow covers 13 dependencies behaviorally and checks the wider graph's
runtime selection. Existing per-library tests supply additional coverage.
Authenticated CIM/WSMan, real SQL Server/LocalDB/FILESTREAM and broader provider
compatibility remain unfinished. Experimental binaries remain unpublished.

## Local service provider

Run `bash tests/windows-compatibility-integration/check-services.sh` from MSYS2
with both PowerShell packages installed. Each STA and MTA process reads
Winmgmt through Get-Service, Get-CimInstance and System.Management. It checks
the running state, display name, host PID and service dependency associations.
The CIM association query returns both directions, so the test requires it to
include every prerequisite identified by the directed WMI query and service
controller. No service control command is issued.

The runner matches loaded DLL hashes against the source archives pinned in
each installed PowerShell build. The [December results](services-20261212.json)
also summarize the installed prerequisite audit and compare its exact package
versions with the two published msys2ur databases. Version differences count
older releases of existing packages. The audit's connection flags refer to
remote WSMan and SQL Server. This local provider check does not exercise either.

## Configuration package source isolation

Run `bash tests/windows-compatibility-integration/check-feed-isolation.sh NEW_OUTPUT`
in CLANG64 and UCRT64 with all ten configuration packages and ProtectedData
installed. The test generates the recipe's build and consumer NuGet configs,
then removes ServiceController from a temporary feed. Each restore must fail
with NU1101 despite the same version being installed. Adding ServiceController
back must allow restore with only ProtectedData supplied by the installed feed.
Each configuration gets a fresh package cache. The test also checks that the
installed-only consumer has a single source.

### Direct MMI association checks

The service check also calls the synchronous and asynchronous MMI associator
and reference APIs with full rows and with keys only. It follows Winmgmt's
prerequisites in the Dependent to Antecedent direction and compares both
result sets with ServiceController. It checks the presence of DisplayName
only on full service rows. Short-lived results are copied while valid, then
read after session disposal and compacting garbage collection.

For extracted packages, run `bash tests/windows-compatibility-integration/check-services.sh EXTRACT_ROOT`
with both prefix directories under EXTRACT_ROOT. Each launcher uses the
corresponding installed .NET runtime. The archive's license closure identifies
the expected source packages, which the check reads from the installed feed.
[December results](associations-20261212.json) cover the installed release 25
and extracted release 26 in both apartments. These checks use the local
provider and do not test remote WSMan.

## Windows library publication on 2026-12-12

The [release record](publication-20261212.json) covers 15 packages per prefix
from the November 9 configuration and libraries builds. The original package
archives had been cleaned. We checked the installed pacman mtree against the
November build information hashes, verified each installed payload file and
matched each NuGet archive to its November SHA-256. We ran
`makepkg --repackage --noconfirm` with the original recipes and verified
every packaged payload file against the same mtree. The new native archives
carry December packaging metadata. The separate December source rebuilds
remain unpublished. The current-user DPAPI pass belongs to November.

A fresh net8.0 consumer per prefix pinned all 15 NuGet versions. The build
used an empty cache, `--source` pointing to the extracted feed and
`-p:RestoreAdditionalProjectSources=` to exclude the SDK's installed feed.
Each restore listed one source and matched every archive byte for byte.
The consumer loaded each assembly from its output directory and enumerated
its types. GitHub release digests matched all 30 archives and eight indexes.

With these indexes, an empty pacman database resolves all PowerShell
7.4.20-26 build requirements except the MMI and SqlClient revisions listed
in the record. Both older packages remain available.

## Local service, performance and event providers

Run in CLANG64 and UCRT64 from the repository root with a fresh output directory.

```sh
bash tests/windows-compatibility-integration/check.sh NEW_OUTPUT --local-providers
```

This read-only mode compares the running EventLog service across
ServiceController, WMI and PerformanceCounter. It matches the PID before
and after reading a live thread count. It then reads a System event in
reverse order and looks up the same record number through WMI and an
EventLog XPath query. It records no event text or process identifiers.
It requires the English Process counter names and a readable nonempty
System log. A service restart or log rotation can invalidate a sample.

The first standalone runs flagged mscoreei.dll. The existing native C probe
queries Windows performance data without a managed runtime. This mode
accepts only Framework module paths also observed by that probe and rejects
managed Framework assemblies. The default document test retains its empty
allowlist and its current-user DPAPI requirement.

[Release 27 results](local-providers-20261212.json) cover 14 provider
assertions plus 36 graph and loading checks per run in standalone .NET and
PowerShell STA and MTA. Both prefixes passed. The separate CLANG64 document
rerun over SSH stopped at current-user DPAPI with access denied. Remote
providers, SQL Server and LocalDB remain unverified.
