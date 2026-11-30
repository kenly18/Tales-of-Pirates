param(
    [string]$CandidateRoot,
    [string]$RuntimeResourceRoot
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$scriptDir = $PSScriptRoot
$goLiveDir = Split-Path -Parent $scriptDir
$repoRoot = Split-Path -Parent (Split-Path -Parent $goLiveDir)
if ([string]::IsNullOrWhiteSpace($CandidateRoot)) {
    $CandidateRoot = Join-Path $repoRoot 'vendor/candidate-sources/mothannakhzaleh-talesofpirate-dx9'
}
$CandidateRoot = (Resolve-Path -LiteralPath $CandidateRoot).Path

function Set-Stack99([string]$Path) {
    [byte[]]$bytes = [IO.File]::ReadAllBytes($Path)
    $output = [IO.MemoryStream]::new()
    $lineStart = 0
    $changed = 0
    $newValue = [Text.Encoding]::ASCII.GetBytes('99')
    $corsairsEggs = @('0422','0423','0424','0425','0426','0427','0428','0429','0430','0431','0571','0573','0574','0575','0576','0577','0679','0910')
    $corsairsStackableItems = @('9500') # Baby Black Dragon Mount; Deguix Corsairs also stacks this item to 99.
    $upgradeItems = @('Fusion Catalyst','Strengthening Scroll','Strengthening Crystal','Equipment Stabilizer','Equipment Catalyst','Great Fusion Catalyst')

    for ($i = 0; $i -le $bytes.Length; $i++) {
        if ($i -ne $bytes.Length -and $bytes[$i] -ne 10) { continue }
        $lineEnd = $i
        if ($lineEnd -gt $lineStart -and $bytes[$lineEnd - 1] -eq 13) { $lineEnd-- }
        $field = 0; $fieldStart = $lineStart
        $id = ''; $name = ''; $type = ''; $stackStart = -1; $stackEnd = -1; $stack = ''
        for ($j = $lineStart; $j -le $lineEnd; $j++) {
            if ($j -ne $lineEnd -and $bytes[$j] -ne 9) { continue }
            $length = $j - $fieldStart
            if ($field -eq 0) { $id = [Text.Encoding]::ASCII.GetString($bytes, $fieldStart, $length) }
            elseif ($field -eq 1) { $name = [Text.Encoding]::ASCII.GetString($bytes, $fieldStart, $length) }
            elseif ($field -eq 10) { $type = [Text.Encoding]::ASCII.GetString($bytes, $fieldStart, $length) }
            elseif ($field -eq 20) { $stackStart = $fieldStart; $stackEnd = $j; $stack = [Text.Encoding]::ASCII.GetString($bytes, $fieldStart, $length) }
            $field++; $fieldStart = $j + 1
        }
        $isGem = $type -in @('49','50')
        $isVoucher = $name -match '(?i)\bGem\b.*\bVoucher\b|\bVoucher\b.*\bGem\b'
        $isCorsairsEgg = $corsairsEggs -contains $id
        $isCorsairsStackableItem = ($corsairsStackableItems -contains $id) -and $name -eq 'Baby Black Dragon Mount'
        $isUpgrade = $upgradeItems -contains $name
        $isBarTicket = $name -eq 'Ticket to Argent Bar'
        if (($isGem -or $isVoucher -or $isCorsairsEgg -or $isCorsairsStackableItem -or $isUpgrade -or $isBarTicket) -and $stackStart -ge 0 -and $stack -ne '99') {
            $output.Write($bytes, $lineStart, $stackStart - $lineStart)
            $output.Write($newValue, 0, $newValue.Length)
            $output.Write($bytes, $stackEnd, $lineEnd - $stackEnd)
            $changed++
        } else {
            $output.Write($bytes, $lineStart, $lineEnd - $lineStart)
        }
        if ($i -lt $bytes.Length) { $output.Write($bytes, $lineEnd, $i + 1 - $lineEnd) }
        $lineStart = $i + 1
    }
    [IO.File]::WriteAllBytes($Path, $output.ToArray())
    Write-Host "Updated $changed rows in $Path"
}

$serverItemInfo = Join-Path $CandidateRoot 'server/GameServer/resource/ItemInfo.txt'
$clientItemInfo = Join-Path $CandidateRoot 'Client/scripts/table/iteminfo.txt'
foreach ($path in @($serverItemInfo, $clientItemInfo)) {
    if (-not (Test-Path -LiteralPath $path -PathType Leaf)) { throw "Missing item table: $path" }
    Set-Stack99 $path
}
if (-not [string]::IsNullOrWhiteSpace($RuntimeResourceRoot)) {
    $runtimeItemInfo = Join-Path $RuntimeResourceRoot 'ItemInfo.txt'
    if (-not (Test-Path -LiteralPath $runtimeItemInfo -PathType Leaf)) { throw "Missing runtime item table: $runtimeItemInfo" }
    Set-Stack99 $runtimeItemInfo
}
Write-Host 'Run Client\compiler_table.bat from the Client folder to rebuild the client iteminfo.bin.'

