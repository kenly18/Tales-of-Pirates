param(
    [switch] $Restart
)

$ErrorActionPreference = 'Stop'
$runtimeRoot = Join-Path $PSScriptRoot 'runtime-local'
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$buildRoot = Split-Path -Parent $PSScriptRoot
$repositoryRoot = Split-Path -Parent $buildRoot
$serverTemplateCandidates = @(
    (Join-Path $buildRoot 'server/GameServer'),
    (Join-Path $repositoryRoot 'vendor/candidate-sources/mothannakhzaleh-talesofpirate-dx9/server/GameServer')
)
$serverTemplateRoot = @($serverTemplateCandidates | Where-Object {
    Test-Path -LiteralPath (Join-Path $_ 'GameServer01.cfg') -PathType Leaf
} | Select-Object -First 1)[0]
if ([string]::IsNullOrWhiteSpace($serverTemplateRoot)) {
    throw 'Could not find the checked-in GameServer map-group templates. Initialize the Mothanna source submodule or run this from the built Go-Live folder.'
}
$gameServerFolder = Join-Path $runtimeRoot 'GameServer'
$baseGameConfigPath = Join-Path $gameServerFolder 'GameServer00.cfg'

function New-MapGroupConfig([string] $templatePath, [string] $destinationPath, [string] $instanceName, [string] $baseConfigPath) {
    if (-not (Test-Path -LiteralPath $templatePath -PathType Leaf)) {
        throw "Missing checked-in map-group template: $templatePath"
    }
    if (-not (Test-Path -LiteralPath $baseConfigPath -PathType Leaf)) {
        throw "Missing local GameServer00 config (kept with local credentials): $baseConfigPath"
    }

    $template = [System.IO.File]::ReadAllText($templatePath)
    $base = [System.IO.File]::ReadAllText($baseConfigPath)
    $mapLines = @([regex]::Matches($template, '(?im)^\s*map\s*=\s*([^\r\n#;]+)') | ForEach-Object {
        'map = ' + $_.Groups[1].Value.Trim()
    })
    if ($mapLines.Count -eq 0) { throw "No map assignments in $templatePath" }

    $lines = [System.Collections.Generic.List[string]]::new()
    $insertedMaps = $false
    foreach ($line in ($base -split '\r?\n')) {
        if ($line -match '^\s*name\s*=') {
            $lines.Add("name = $instanceName")
            foreach ($mapLine in $mapLines) { $lines.Add($mapLine) }
            $insertedMaps = $true
            continue
        }
        if ($line -match '^\s*map\s*=') { continue }
        if ($line -match '^\s*log_dir\s*=') {
            $lines.Add("log_dir = LOG\\$instanceName")
            continue
        }
        $lines.Add($line)
    }
    if (-not $insertedMaps) { throw "Could not find the name setting in $baseConfigPath" }

    $rendered = ($lines -join "`r`n").TrimEnd("`r", "`n") + "`r`n"
    [System.IO.File]::WriteAllText($destinationPath, $rendered, [System.Text.Encoding]::Default)
    $logPath = Join-Path $gameServerFolder ("LOG\\$instanceName")
    New-Item -ItemType Directory -Path $logPath -Force | Out-Null
}

# Derive each map-group config from the local GameServer00 settings. This preserves
# the machine's SQL password and shared login info while taking only map assignments
# from the checked-in templates.
foreach ($instanceName in @('GameServer01', 'GameServer02', 'GameServer03')) {
    $templatePath = Join-Path $serverTemplateRoot "$instanceName.cfg"
    $destinationPath = Join-Path $gameServerFolder "$instanceName.cfg"
    New-MapGroupConfig $templatePath $destinationPath $instanceName $baseGameConfigPath
}

$services = @(
    @{ Label = 'AccountServer'; ProcessName = 'AccountServer'; Config = 'AccountServer.cfg'; Exe = 'AccountServer.exe'; Args = 'AccountServer.cfg'; Required = @('(?im)^\s*listen_ip\s*=\s*127\.0\.0\.1\s*$', '(?im)^\s*dbserver\s*=\s*\.\\SQLEXPRESS\s*$') },
    @{ Label = 'GateServer'; ProcessName = 'GateServer'; Config = 'GateServer.cfg'; Exe = 'GateServer.exe'; Args = 'GateServer.cfg'; Required = @('(?im)^\s*IP\s*=\s*127\.0\.0\.1\s*$') },
    @{ Label = 'GroupServer'; ProcessName = 'GroupServer'; Config = 'GroupServer.cfg'; Exe = 'GroupServer.exe'; Args = 'GroupServer.cfg'; Required = @('(?im)^\s*Listen_IP\s*=\s*127\.0\.0\.1\s*$', '(?im)^\s*IP\s*=\s*\.\\SQLEXPRESS\s*$') },
    @{ Label = 'GameServer00'; ProcessName = 'GameServer'; Config = 'GameServer00.cfg'; Exe = 'GameServer.exe'; Args = 'GameServer00.cfg'; Required = @('(?im)^\s*gate\s*=\s*127\.0\.0\.1\s*,\s*1971\b', '(?im)^\s*db_ip\s*=\s*\.\\SQLEXPRESS\s*$') },
    @{ Label = 'GameServer01'; ProcessName = 'GameServer'; Config = 'GameServer01.cfg'; Exe = 'GameServer.exe'; Args = 'GameServer01.cfg'; Required = @('(?im)^\s*gate\s*=\s*127\.0\.0\.1\s*,\s*1971\b', '(?im)^\s*db_ip\s*=\s*\.\\SQLEXPRESS\s*$') },
    @{ Label = 'GameServer02'; ProcessName = 'GameServer'; Config = 'GameServer02.cfg'; Exe = 'GameServer.exe'; Args = 'GameServer02.cfg'; Required = @('(?im)^\s*gate\s*=\s*127\.0\.0\.1\s*,\s*1971\b', '(?im)^\s*db_ip\s*=\s*\.\\SQLEXPRESS\s*$') },
    @{ Label = 'GameServer03'; ProcessName = 'GameServer'; Config = 'GameServer03.cfg'; Exe = 'GameServer.exe'; Args = 'GameServer03.cfg'; Required = @('(?im)^\s*gate\s*=\s*127\.0\.0\.1\s*,\s*1971\b', '(?im)^\s*db_ip\s*=\s*\.\\SQLEXPRESS\s*$') }
)

function Get-ProcessesForConfig([string] $exePath, [string] $processName, [string] $configName) {
    try {
        $all = @(Get-CimInstance -ClassName Win32_Process -Filter "Name='$processName.exe'" -ErrorAction Stop)
    }
    catch {
        throw "Could not safely inspect running $processName processes. Run this launcher from regular Windows PowerShell on the server desktop. $($_.Exception.Message)"
    }

    return @($all | Where-Object {
        [string]::Equals([string]$_.ExecutablePath, $exePath, [StringComparison]::OrdinalIgnoreCase) -and
        $_.CommandLine -and $_.CommandLine.IndexOf($configName, [StringComparison]::OrdinalIgnoreCase) -ge 0
    })
}

foreach ($service in $services) {
    $folder = Join-Path $runtimeRoot $service.ProcessName
    $exePath = Join-Path $folder $service.Exe
    $configPath = Join-Path $folder $service.Config

    if (-not (Test-Path -LiteralPath $exePath -PathType Leaf)) {
        throw "Missing rebuilt executable: $exePath"
    }
    if (-not (Test-Path -LiteralPath $configPath -PathType Leaf)) {
        throw "Missing local runtime config: $configPath"
    }

    $config = [System.IO.File]::ReadAllText($configPath)
    foreach ($requiredPattern in $service.Required) {
        if ($config -notmatch $requiredPattern) {
            throw "$($service.Label) is not configured for loopback/local SQL. Missing pattern: $requiredPattern"
        }
    }

    if ($service.ProcessName -in @('GroupServer', 'GameServer')) {
        $resourcePath = Join-Path $folder 'resource'
        if (-not (Test-Path -LiteralPath $resourcePath -PathType Container)) {
            throw "Missing local resource directory: $resourcePath"
        }
    }

    $matchingProcesses = @(Get-ProcessesForConfig $exePath $service.ProcessName $service.Config)
    if ($matchingProcesses.Count -gt 0 -and -not $Restart) {
        Write-Host "$($service.Label) is already running from this Go-Live runtime; leaving it running."
        continue
    }

    foreach ($existing in $matchingProcesses) {
        Stop-Process -Id $existing.ProcessId -Force
        Wait-Process -Id $existing.ProcessId -Timeout 10 -ErrorAction SilentlyContinue
    }

    $stdout = Join-Path $folder "start-$($service.Label)-$stamp.stdout.log"
    $stderr = Join-Path $folder "start-$($service.Label)-$stamp.stderr.log"
    $process = Start-Process -FilePath $exePath -WorkingDirectory $folder -WindowStyle Hidden `
        -ArgumentList $service.Args -RedirectStandardOutput $stdout -RedirectStandardError $stderr -PassThru

    Start-Sleep -Seconds 2
    $process.Refresh()
    if ($process.HasExited) {
        throw "$($service.Label) exited with code $($process.ExitCode). Review its local log files under $folder."
    }

    Write-Host "Started $($service.Label) from the rebuilt local runtime."
}

Write-Host 'Startup sequence finished. Four GameServer map groups are running; review their logs before launching the client.'