# Asynchronous CIM result ownership

MMI3 3.0.0-18 clones an incoming instance, class, subscription indication or
method result before dispatch. When callbacks are suppressed, the observer
never receives the clone. When OnNext throws, transfer fails. In either case
the ordinary lifetime mode left the clone alive after the callback returned.
The CLANG64 baseline reproduced eight such cases. Disposal or finalization
later released these objects.

Release 19 records successful transfer as soon as OnNext returns. Each proxy
disposes an undelivered result in its finally block. Recording the transfer
before completion processing protects a retained result if completion fails.
Shortened results remain scoped to the callback.

The test calls the actual proxy methods with borrowed inputs from the native
MI fixture. It counts deletes immediately after dispatch and again after
observer disposal. It checks suppression through the callback receiver's
suppression flag, exception identity and callback context restoration.
It does not simulate a network cancellation or test a remote provider.

From the recipe directory, use a fresh output directory for each run.

```sh
MMI_RESULT_TEST=AsyncResultChecks bash check-sync-results.sh baseline "$MINGW_PREFIX/lib/dotnet/library-packs" --baseline
makepkg --noconfirm
MMI_RESULT_TEST=AsyncResultChecks bash check-sync-results.sh focused src/feed
```

The baseline requires the previous installed version. The package check runs
the fixed suite for the newly built feed and verifies the restored archive
and runtime DLL against that feed. The [source replay](source-audit-20261212.json)
covers all 25 patches with zero fuzz. Five implementation files changed.

The [results](package-results-20261212.json) include a separate local provider
check. We extracted PowerShell 7.4.20-26 into scratch directories, replaced
only Microsoft.Management.Infrastructure.dll with the new implementation
from each feed, and ran the [service fixture](../windows-compatibility-integration/ServiceProvider.ps1)
in STA and MTA. The loaded MMI hash matched the new feed. WMI and
ServiceController matched their original package archives. These are isolated
integration tests. The original PowerShell archives still bundle release 18.

## PowerShell 7.4.20-27

Both [rebuilt packages](powershell-results-20261212.json) require MMI3
3.0.0-19 at build time. Their bundled MMI DLLs match that release. Of 93
NuGet inputs per environment, only MMI changed from PowerShell release 26.
The CLANG64 source lock matches the new license closure. UCRT64 uses its
own native owners and hashes.

With release 19 installed, run `makepkg --cleanbuild --noconfirm` from the
PowerShell recipe in each MSYS2 environment. Extract the packages and the
resolved runtime archives into a fresh root. The following commands assume
the extraction root is named runtime. Run the first command in each prefix.

```sh
bash tests/mmi-sync-results/check-powershell.sh "results-${MSYSTEM,,}" "runtime/${MSYSTEM,,}"
bash tests/powershell-deps/check-runtime-only.sh runtime smoke
bash tests/windows-compatibility-integration/check-services.sh "$PWD/runtime"
bash tests/sqlclient-results/check.sh "$PWD/runtime"
```

Each STA and MTA run passed 409 synchronous checks and 24 asynchronous
lifetime cases. The native peer is loaded by absolute path in the test
process. The runtime-only check runs separately with no SDK or installed
feed. The SqlClient fixture uses a loopback TDS peer.

After installing both native packages on the build host, we repeated the
service check and verified all installed dependencies and package owners.

```sh
pacman -Qkk mingw-w64-{clang,ucrt}-x86_64-powershell
/usr/bin/python3 tests/powershell-deps/audit-installed-prerequisites.py /clang64 /ucrt64
bash tests/windows-compatibility-integration/check-services.sh
```

The SDK emitted CA1846 warnings. Build logs also contain CA1052 and, in
CLANG64, NETSDK1106. Both builds completed successfully. No real SQL
Server, LocalDB or authenticated remote WSMan test ran.
