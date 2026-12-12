$ErrorActionPreference = 'Stop'
$a = [Reflection.Assembly]::Load('Humanizer')
if ($a.Location -ne (Join-Path $PSHOME 'Humanizer.dll')) { throw 'Unexpected assembly' }
$r = [Resources.ResourceManager]::new('Humanizer.Properties.Resources', $a)
$count = 0
foreach ($item in Get-ChildItem "$PSHOME/*/Humanizer.resources.dll") {
    $culture = [cultureinfo]::GetCultureInfo($item.Directory.Name)
    $satellite = $a.GetSatelliteAssembly($culture)
    if ($satellite.Location -ne $item.FullName) { throw $item.FullName }
    $set = $r.GetResourceSet($culture, $true, $false)
    if (!$set -or !$set.GetEnumerator().MoveNext()) { throw "Empty resource set for $culture" }
    $count++
}
if ($count -ne 49) { throw "Unexpected satellite count $count" }
if ($r.GetString('TimeSpanHumanize_MultipleMinutes',[cultureinfo]'fil-PH') -cne '{0} minuto') { throw 'Filipino lookup failed' }
"PASS $count Humanizer resource sets and Filipino lookup"
