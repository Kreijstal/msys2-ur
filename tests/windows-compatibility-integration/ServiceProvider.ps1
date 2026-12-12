param([Parameter(Mandatory)][ValidateSet('STA','MTA')][string]$Mode)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
if ([Threading.Thread]::CurrentThread.GetApartmentState().ToString() -ne $Mode) {
    throw "Wrong apartment for $Mode"
}

# Querying the local WMI provider brings Winmgmt into use. Never control services.
$cim = Get-CimInstance -ClassName Win32_Service -Filter "Name='Winmgmt'"
$wmi = [System.Management.ManagementObject]::new("Win32_Service.Name='Winmgmt'")
$service = Get-Service -Name Winmgmt
try {
    $wmi.Get()
    $service.Refresh()
    if ($service.Status -ne 'Running' -or $cim.State -ne 'Running' -or $wmi['State'] -ne 'Running') {
        throw 'Winmgmt state mismatch'
    }
    if ($service.DisplayName -cne $cim.DisplayName -or $cim.DisplayName -cne $wmi['DisplayName']) {
        throw 'Service display name mismatch'
    }
    if (!$cim.ProcessId -or $cim.ProcessId -ne $wmi['ProcessId']) { throw 'Service PID mismatch' }
    $process = Get-CimInstance Win32_Process -Filter "ProcessId=$($cim.ProcessId)"
    try {
        if ($process.ProcessId -ne $cim.ProcessId) { throw 'Service host lookup failed' }
    } finally { if ($process) { $process.Dispose() } }

    $controllers = $service.ServicesDependedOn
    $related = $wmi.GetRelated('Win32_Service','Win32_DependentService',$null,$null,'Antecedent','Dependent',$false,$null)
    $associates = @(Get-CimAssociatedInstance -InputObject $cim -Association Win32_DependentService -ResultClassName Win32_Service)
    try {
        $names = @($controllers | ForEach-Object ServiceName | Sort-Object)
        $managed = @($related | ForEach-Object { try { $_['Name'] } finally { $_.Dispose() } } | Sort-Object)
        $associated = @($associates | ForEach-Object Name)
        if ('RpcSs' -notin $names -or (Compare-Object $names $managed)) {
            throw "ServiceController and WMI prerequisites differ ($names vs $managed)"
        }
        foreach ($name in $names) {
            if ($name -notin $associated) { throw "CIM association missing $name" }
        }
    } finally {
        foreach ($item in $controllers + $associates) { $item.Dispose() }
        $related.Dispose()
    }
    Add-Type -Path (Join-Path $PSScriptRoot ServiceAssociations.cs) -ReferencedAssemblies @(
        [Microsoft.Management.Infrastructure.CimInstance].Assembly.Location,
        "System.Linq", "System.Collections", "System.Threading")
    $directQueries = [ServiceAssociations]::Run($cim, [string[]]$names)
    $hashes = @{}
    foreach ($assembly in @([Microsoft.Management.Infrastructure.CimInstance].Assembly,
                             [System.Management.ManagementObject].Assembly,
                             [System.ServiceProcess.ServiceController].Assembly)) {
        if (!$assembly.Location.StartsWith(($PSHOME + "\"), [StringComparison]::OrdinalIgnoreCase)) {
            throw "Unexpected runtime assembly $($assembly.Location)"
        }
        $hashes[$assembly.GetName().Name] = (Get-FileHash $assembly.Location).Hash
    }
    [pscustomobject]@{ mode=$Mode; version=$PSVersionTable.PSVersion.ToString()
        prerequisites=$names; directQueries=$directQueries; hashes=$hashes } | ConvertTo-Json -Compress
} finally {
    $service.Dispose()
    $wmi.Dispose()
    $cim.Dispose()
}
