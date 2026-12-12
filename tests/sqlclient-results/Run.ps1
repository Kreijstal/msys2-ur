param([Parameter(Mandatory)][string]$Archive, [Parameter(Mandatory)][string]$Mode)
$ErrorActionPreference = 'Stop'
$sql = [Reflection.Assembly]::Load('System.Data.SqlClient')
if (!$sql.Location.StartsWith(($PSHOME + "\"),[StringComparison]::OrdinalIgnoreCase)) { throw $sql.Location }
if ([Threading.Thread]::CurrentThread.GetApartmentState().ToString() -ne $Mode) { throw 'Wrong apartment' }
$closure = Get-Content -Raw (Join-Path $PSHOME '../../../share/doc/powershell/license-closure.json') | ConvertFrom-Json
if ((Get-FileHash $Archive).Hash -ne $closure.source_nuget_archives.'system.data.sqlclient.4.9.1.nupkg'.sha256) {
    throw 'SqlClient source archive differs from the PowerShell build input'
}
$zip = [IO.Compression.ZipFile]::OpenRead($Archive)
try {
    $stream = $zip.GetEntry('runtimes/win/lib/net8.0/System.Data.SqlClient.dll').Open()
    try { $expected = [Convert]::ToHexString([Security.Cryptography.SHA256]::HashData($stream)) }
    finally { $stream.Dispose() }
} finally { $zip.Dispose() }
if ((Get-FileHash $sql.Location).Hash -ne $expected) { throw 'SqlClient DLL mismatch' }
Add-Type -Path (Join-Path $PSScriptRoot SqlResults.cs) -ReferencedAssemblies @(
    $sql.Location,'System.Data.Common','System.ComponentModel.TypeConverter','System.ComponentModel','System.ComponentModel.Primitives','System.Net.Primitives',
    'System.Net.Sockets','System.Memory','System.Threading','System.Collections','System.Xml.ReaderWriter')
$null = [SqlResults]::Run().WaitAsync([TimeSpan]::FromSeconds(45)).GetAwaiter().GetResult()
"PASS SqlClient DataAdapter and sequential reader $([Threading.Thread]::CurrentThread.GetApartmentState()) $((Get-FileHash $sql.Location).Hash)"
