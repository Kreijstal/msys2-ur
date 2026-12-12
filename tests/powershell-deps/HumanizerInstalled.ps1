# Run inside the packaged PowerShell host. Read only the installed source feed.
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
$prefix = [IO.Path]::GetFullPath((Join-Path $PSHOME '../../..'))
$file = 'humanizer.core.2.14.1.nupkg'
$archivePath = Join-Path $prefix "lib/dotnet/library-packs/$file"
$closure = Get-Content -Raw (Join-Path $prefix 'share/doc/powershell/license-closure.json') | ConvertFrom-Json
if ((Get-FileHash $archivePath).Hash -ne $closure.source_nuget_archives.$file.sha256) {
    throw 'Humanizer archive differs from the PowerShell build input'
}
$assembly = [Reflection.Assembly]::Load('Humanizer')
if ($assembly.Location -ne (Join-Path $PSHOME 'Humanizer.dll')) { throw "Unexpected path $($assembly.Location)" }
$identity = $assembly.GetName()
if ($identity.Version -ne [version]'2.14.0.0' -or
    [Convert]::ToHexString($identity.GetPublicKeyToken()) -ne '979442B78DFC278E') {
    throw "Unexpected identity $identity"
}
$archive = [IO.Compression.ZipFile]::OpenRead($archivePath)
try {
    $stream = $archive.GetEntry('lib/net8.0/Humanizer.dll').Open()
    try { $expected = [Convert]::ToHexString([Security.Cryptography.SHA256]::HashData($stream)) }
    finally { $stream.Dispose() }
} finally { $archive.Dispose() }
if ((Get-FileHash $assembly.Location).Hash -ne $expected) { throw 'Incorrect Humanizer runtime asset' }
if ([Humanizer.InflectorExtensions]::Pluralize('person', $true) -cne 'people' -or
    [Humanizer.InflectorExtensions]::Singularize('people', $true, $false) -cne 'person' -or
    [Humanizer.InflectorExtensions]::Underscore('SomePropertyName') -cne 'some_property_name') {
    throw 'Humanizer inflection or casing failed'
}
"PASS $prefix PowerShell $($PSVersionTable.PSVersion) Humanizer .NET 8 $expected"
