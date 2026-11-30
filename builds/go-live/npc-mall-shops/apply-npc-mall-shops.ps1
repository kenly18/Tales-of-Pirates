param(
    [string]$CandidateRoot,
    [string]$RuntimeResourceRoot
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$overlayDir = $PSScriptRoot
$goLiveDir = Split-Path -Parent $overlayDir
$repoRoot = Split-Path -Parent (Split-Path -Parent $goLiveDir)
if ([string]::IsNullOrWhiteSpace($CandidateRoot)) {
    $CandidateRoot = Join-Path $repoRoot 'vendor\candidate-sources\mothannakhzaleh-talesofpirate-dx9'
}
$CandidateRoot = (Resolve-Path -LiteralPath $CandidateRoot).Path

$serverRoot = Join-Path $CandidateRoot 'server\GameServer\resource'
$clientItemInfo = Join-Path $CandidateRoot 'Client\scripts\table\iteminfo.txt'
$npcScript = Join-Path $serverRoot 'script\MisScript\NpcScript01.lua'
$mallRoot = Join-Path $serverRoot 'script\shop'

$mallCategories = @(
    [pscustomobject]@{ Name = 'Fairy'; File = 'fairy.lua'; ExpectedCount = 42 },
    [pscustomobject]@{ Name = 'Leveling'; File = 'leveling.lua'; ExpectedCount = 8 },
    [pscustomobject]@{ Name = 'Forging'; File = 'forging.lua'; ExpectedCount = 9 },
    [pscustomobject]@{ Name = 'Tickets'; File = 'tickets.lua'; ExpectedCount = 13 }
)

function Read-MallItemIds([string]$path) {
    if (-not (Test-Path -LiteralPath $path -PathType Leaf)) {
        throw "Required Item Mall source not found: $path"
    }

    $ids = [System.Collections.Generic.List[int]]::new()
    $seen = [System.Collections.Generic.HashSet[int]]::new()
    foreach ($line in [System.IO.File]::ReadAllLines($path, [System.Text.Encoding]::UTF8)) {
        if ($line -notmatch '^\s*IGS\..*=\s*AddMallPack\(') { continue }

        foreach ($match in [regex]::Matches($line, '\bID\s*=\s*(\d+)')) {
            $id = [int]$match.Groups[1].Value
            if ($seen.Add($id)) { $ids.Add($id) }
        }
        foreach ($match in [regex]::Matches($line, '\{((?:\s*\d+\s*,?)+)\}')) {
            foreach ($idText in [regex]::Matches($match.Groups[1].Value, '\d+')) {
                $id = [int]$idText.Value
                if ($seen.Add($id)) { $ids.Add($id) }
            }
        }
    }
    return $ids.ToArray()
}

function Find-ByteSequence([byte[]]$haystack, [byte[]]$needle, [int]$startAt = 0) {
    for ($i = $startAt; $i -le $haystack.Length - $needle.Length; $i++) {
        $match = $true
        for ($j = 0; $j -lt $needle.Length; $j++) {
            if ($haystack[$i + $j] -ne $needle[$j]) { $match = $false; break }
        }
        if ($match) { return $i }
    }
    return -1
}

function Set-ManagedBlockAfterAnchor(
    [string]$path,
    [string]$anchor,
    [string]$beginMarker,
    [string]$endMarker,
    [string]$block
) {
    $bytes = [System.IO.File]::ReadAllBytes($path)
    $ascii = [System.Text.Encoding]::ASCII
    $beginBytes = $ascii.GetBytes($beginMarker)
    $endBytes = $ascii.GetBytes($endMarker)
    $block = $block.TrimEnd([char[]]"`r`n") + "`r`n"
    $blockBytes = $ascii.GetBytes($block)
    $begin = Find-ByteSequence $bytes $beginBytes

    if ($begin -ge 0) {
        $end = Find-ByteSequence $bytes $endBytes ($begin + $beginBytes.Length)
        if ($end -lt 0) { throw "Found $beginMarker without $endMarker in $path." }
        $suffixStart = $end + $endBytes.Length
        $stream = [System.IO.MemoryStream]::new()
        try {
            $stream.Write($bytes, 0, $begin)
            $stream.Write($blockBytes, 0, $blockBytes.Length)
            $stream.Write($bytes, $suffixStart, $bytes.Length - $suffixStart)
            [System.IO.File]::WriteAllBytes($path, $stream.ToArray())
            return 'updated'
        }
        finally { $stream.Dispose() }
    }

    $anchorBytes = $ascii.GetBytes($anchor)
    $anchorStart = Find-ByteSequence $bytes $anchorBytes
    if ($anchorStart -lt 0) { throw "Could not find insertion anchor in $path`: $anchor" }
    if ((Find-ByteSequence $bytes $anchorBytes ($anchorStart + $anchorBytes.Length)) -ge 0) {
        throw "Insertion anchor is not unique in $path`: $anchor"
    }
    $insertAt = $anchorStart + $anchorBytes.Length
    while ($insertAt -lt $bytes.Length -and $bytes[$insertAt] -ne 10) { $insertAt++ }
    if ($insertAt -lt $bytes.Length) { $insertAt++ }

    $stream = [System.IO.MemoryStream]::new()
    try {
        $stream.Write($bytes, 0, $insertAt)
        $stream.Write($blockBytes, 0, $blockBytes.Length)
        $stream.Write($bytes, $insertAt, $bytes.Length - $insertAt)
        [System.IO.File]::WriteAllBytes($path, $stream.ToArray())
        return 'added'
    }
    finally { $stream.Dispose() }
}

function Set-ItemBuyPricesToOne([string]$path, [System.Collections.Generic.HashSet[int]]$ids) {
    $bytes = [System.IO.File]::ReadAllBytes($path)
    $output = [System.IO.MemoryStream]::new()
    $found = [System.Collections.Generic.HashSet[int]]::new()
    $changed = 0
    $lineStart = 0

    while ($lineStart -lt $bytes.Length) {
        $lineEnd = $lineStart
        while ($lineEnd -lt $bytes.Length -and $bytes[$lineEnd] -ne 10) { $lineEnd++ }
        $firstTab = -1
        for ($i = $lineStart; $i -lt $lineEnd; $i++) {
            if ($bytes[$i] -eq 9) { $firstTab = $i; break }
        }

        $itemId = 0
        if ($firstTab -gt $lineStart) {
            $idText = [System.Text.Encoding]::ASCII.GetString($bytes, $lineStart, $firstTab - $lineStart)
            if ([int]::TryParse($idText, [ref]$itemId) -and $ids.Contains($itemId)) {
                $tabCount = 0
                $priceStart = -1
                $priceEnd = -1
                for ($i = $firstTab; $i -lt $lineEnd; $i++) {
                    if ($bytes[$i] -eq 9) {
                        $tabCount++
                        if ($tabCount -eq 22) { $priceStart = $i + 1 }
                        elseif ($tabCount -eq 23) { $priceEnd = $i; break }
                    }
                }
                if ($priceStart -lt 0 -or $priceEnd -lt $priceStart) {
                    throw "Could not locate ItemInfo lPrice (field 23) for item $itemId in $path."
                }

                [void]$found.Add($itemId)
                $oldPrice = [System.Text.Encoding]::ASCII.GetString($bytes, $priceStart, $priceEnd - $priceStart)
                if ($oldPrice -ne '1') { $changed++ }
                $output.Write($bytes, $lineStart, $priceStart - $lineStart)
                $output.WriteByte(49)
                $output.Write($bytes, $priceEnd, $lineEnd - $priceEnd)
            }
            else {
                $output.Write($bytes, $lineStart, $lineEnd - $lineStart)
            }
        }
        else {
            $output.Write($bytes, $lineStart, $lineEnd - $lineStart)
        }
        if ($lineEnd -lt $bytes.Length) { $output.WriteByte(10) }
        $lineStart = $lineEnd + 1
    }

    if ($found.Count -ne $ids.Count) {
        $missing = @($ids | Where-Object { -not $found.Contains($_) } | Sort-Object)
        throw "ItemInfo table $path is missing mall item IDs: $($missing -join ', ')"
    }
    [System.IO.File]::WriteAllBytes($path, $output.ToArray())
    $output.Dispose()
    return [pscustomobject]@{ Path = $path; ItemRows = $found.Count; PricesChanged = $changed }
}

function Format-TradeStock([string]$categoryName, [int[]]$itemIds) {
    $lines = [System.Collections.Generic.List[string]]::new()
    $lines.Add("-- BEGIN GO-LIVE NPC MALL SHOP: $categoryName")
    $lines.Add("Text(1, `"$categoryName Item Mall goods (1 Gold)`", BuyPage)")
    $lines.Add('InitTrade()')
    foreach ($id in $itemIds) { $lines.Add("Other($id)") }
    $lines.Add("-- END GO-LIVE NPC MALL SHOP: $categoryName")
    return $lines -join "`r`n"
}

$stock = @{}
$allMallItemIds = [System.Collections.Generic.HashSet[int]]::new()
foreach ($category in $mallCategories) {
    $categoryPath = Join-Path $mallRoot $category.File
    $ids = @(Read-MallItemIds $categoryPath | Sort-Object)
    if ($ids.Count -ne $category.ExpectedCount) {
        throw "$($category.Name) Item Mall source has $($ids.Count) distinct items; expected $($category.ExpectedCount)."
    }
    if ($ids.Count -gt 120) { throw "$($category.Name) exceeds the NPC shop's 120-item limit." }
    $stock[$category.Name] = $ids
    foreach ($id in $ids) { [void]$allMallItemIds.Add([int]$id) }
}

$sennaStock = @($stock.Leveling + $stock.Forging + $stock.Tickets | Sort-Object -Unique)
if ($sennaStock.Count -gt 120) { throw "Senna's shop exceeds the NPC shop's 120-item limit." }
$mallIds = [System.Collections.Generic.HashSet[int]]::new()
foreach ($id in $allMallItemIds) { [void]$mallIds.Add([int]$id) }

$requiredPaths = @(
    (Join-Path $serverRoot 'ItemInfo.txt'),
    $clientItemInfo,
    $npcScript
)
foreach ($path in $requiredPaths) {
    if (-not (Test-Path -LiteralPath $path -PathType Leaf)) {
        throw "Required resource not found: $path"
    }
}

$peterLines = [System.Collections.Generic.List[string]]::new()
$peterLines.Add('-- BEGIN GO-LIVE JOB UPGRADES')
$peterLines.Add('Text(1, "Job class upgrades", JumpPage, 80)')
$peterLines.Add('Talk(80, "Peter can promote you once you meet the level requirement. Quest items and fees are not required.")')
$peterLines.Add('Text(80, "Choose a first job", JumpPage, 81)')
$peterLines.Add('Text(80, "Choose a second job", JumpPage, 82)')
$peterLines.Add('Text(80, "Return", JumpPage, 1)')
$peterLines.Add('Talk(81, "First jobs require level 10 or higher.")')
$firstJobs = @(
    [pscustomobject]@{ Name = 'Swordsman'; Id = 1 },
    [pscustomobject]@{ Name = 'Hunter'; Id = 2 },
    [pscustomobject]@{ Name = 'Sailor'; Id = 3 },
    [pscustomobject]@{ Name = 'Explorer'; Id = 4 },
    [pscustomobject]@{ Name = 'Herbalist'; Id = 5 },
    [pscustomobject]@{ Name = 'Artisan'; Id = 6 },
    [pscustomobject]@{ Name = 'Merchant'; Id = 7 }
)
foreach ($job in $firstJobs) { $peterLines.Add("Text(81, `"$($job.Name)`", JumpPage, $($job.Id + 110))") }
$peterLines.Add('Text(81, "Back", JumpPage, 80)')
$peterLines.Add('Talk(82, "Choose your current first job to see its second-job upgrades. Level 40 or higher is required.")')
$secondJobGroups = @(
    [pscustomobject]@{ Parent = 1; Name = 'Swordsman'; Jobs = @(@{ Name = 'Champion'; Id = 8 }, @{ Name = 'Crusader'; Id = 9 }, @{ Name = 'White Knight'; Id = 10 }) },
    [pscustomobject]@{ Parent = 2; Name = 'Hunter'; Jobs = @(@{ Name = 'Animal Tamer'; Id = 11 }, @{ Name = 'Sharpshooter'; Id = 12 }) },
    [pscustomobject]@{ Parent = 3; Name = 'Sailor'; Jobs = @(@{ Name = 'Captain'; Id = 15 }) },
    [pscustomobject]@{ Parent = 4; Name = 'Explorer'; Jobs = @(@{ Name = 'Voyager'; Id = 16 }) },
    [pscustomobject]@{ Parent = 5; Name = 'Herbalist'; Jobs = @(@{ Name = 'Cleric'; Id = 13 }, @{ Name = 'Seal Master'; Id = 14 }) },
    [pscustomobject]@{ Parent = 6; Name = 'Artisan'; Jobs = @(@{ Name = 'Engineer'; Id = 18 }) },
    [pscustomobject]@{ Parent = 7; Name = 'Merchant'; Jobs = @(@{ Name = 'Upstart'; Id = 17 }) }
)
foreach ($group in $secondJobGroups) { $peterLines.Add("Text(82, `"$($group.Name)`", JumpPage, $($group.Parent + 82))") }
$peterLines.Add('Text(82, "Back", JumpPage, 80)')

$successPage = 120
$failurePage = 121
foreach ($group in $secondJobGroups) {
    $groupPage = $group.Parent + 82
    $peterLines.Add("Talk($groupPage, `"$($group.Name) upgrades require level 40 or higher.`")")
    foreach ($job in $group.Jobs) {
        $page = 100 + $job.Id - 8
        $peterLines.Add("Text($groupPage, `"$($job.Name)`", JumpPage, $page)")
    }
    $peterLines.Add("Text($groupPage, `"Back`", JumpPage, 82)")
}

foreach ($job in $firstJobs) {
    $page = $job.Id + 110
    $peterLines.Add("Talk($page, `"Become a $($job.Name)? This requires level 10 or higher.`")")
    $peterLines.Add('InitTrigger()')
    $peterLines.Add('TriggerCondition(1, LvCheck, ">", 9)')
    $peterLines.Add('TriggerCondition(1, PfEqual, 0)')
    $peterLines.Add("TriggerAction(1, SetProfession, $($job.Id))")
    $peterLines.Add("TriggerAction(1, JumpPage, $successPage)")
    $peterLines.Add("TriggerFailure(1, JumpPage, $failurePage)")
    $peterLines.Add("Text($page, `"Confirm first-job upgrade`", MultiTrigger, GetMultiTrigger(), 1)")
    $peterLines.Add("Text($page, `"Cancel`", JumpPage, 81)")
}

foreach ($group in $secondJobGroups) {
    foreach ($job in $group.Jobs) {
        $page = 100 + $job.Id - 8
        $peterLines.Add("Talk($page, `"Become a $($job.Name)? This requires level 40 or higher.`")")
        $peterLines.Add('InitTrigger()')
        $peterLines.Add('TriggerCondition(1, LvCheck, ">", 39)')
        $peterLines.Add("TriggerCondition(1, PfEqual, $($group.Parent))")
        $peterLines.Add("TriggerAction(1, SetProfession, $($job.Id))")
        $peterLines.Add("TriggerAction(1, JumpPage, $successPage)")
        $peterLines.Add("TriggerFailure(1, JumpPage, $failurePage)")
        $peterLines.Add("Text($page, `"Confirm second-job upgrade`", MultiTrigger, GetMultiTrigger(), 1)")
        $peterLines.Add("Text($page, `"Cancel`", JumpPage, $($group.Parent + 82))")
    }
}
$peterLines.Add("Talk($successPage, `"Congratulations! You are now a member of your chosen job class.`")")
$peterLines.Add("Text($successPage, `"Return`", JumpPage, 1)")
$peterLines.Add("Talk($failurePage, `"You do not meet the level or current-job requirement for this upgrade.`")")
$peterLines.Add("Text($failurePage, `"Return`", JumpPage, 80)")
$peterLines.Add('-- END GO-LIVE JOB UPGRADES')
$peterBlock = $peterLines -join "`r`n"
$pageMap = @{
    80 = 2
    81 = 3
    82 = 4
    83 = 5
    84 = 6
    85 = 7
    86 = 8
    87 = 9
    88 = 10
    89 = 11
    111 = 12
    112 = 13
    113 = 14
    114 = 15
    115 = 16
    116 = 17
    117 = 18
    100 = 19
    101 = 20
    102 = 21
    103 = 22
    104 = 23
    107 = 24
    108 = 25
    105 = 26
    106 = 27
    110 = 28
    109 = 29
    120 = 30
    121 = 31
}
foreach ($oldPage in $pageMap.Keys) {
    $newPage = $pageMap[$oldPage]
    $peterBlock = [regex]::Replace($peterBlock, "(?m)^((?:Talk|Text)\()$oldPage(?=\s*,)", ('${1}' + $newPage))
    $peterBlock = [regex]::Replace($peterBlock, "(JumpPage,\s*)$oldPage(?=\s*[,)])", ('${1}' + $newPage))
}

$mirriamBlock = Format-TradeStock 'Mirriam Fairy' $stock.Fairy
$sennaBlock = Format-TradeStock 'Senna' $sennaStock

$priceUpdates = @()
$priceUpdates += Set-ItemBuyPricesToOne (Join-Path $serverRoot 'ItemInfo.txt') $mallIds
$priceUpdates += Set-ItemBuyPricesToOne $clientItemInfo $mallIds

$scriptUpdates = @()
$scriptUpdates += Set-ManagedBlockAfterAnchor $npcScript 'function r_talk09 ()' '-- BEGIN GO-LIVE NPC MALL SHOP: Mirriam Fairy' '-- END GO-LIVE NPC MALL SHOP: Mirriam Fairy' $mirriamBlock
$scriptUpdates += Set-ManagedBlockAfterAnchor $npcScript 'Talk(1, "Senna: Hi, I am the image consultant for Argent City.' '-- BEGIN GO-LIVE NPC MALL SHOP: Senna' '-- END GO-LIVE NPC MALL SHOP: Senna' $sennaBlock
$scriptUpdates += Set-ManagedBlockAfterAnchor $npcScript 'Talk(1, "Peter: Hi, I am the Guard, Peter.' '-- BEGIN GO-LIVE JOB UPGRADES' '-- END GO-LIVE JOB UPGRADES' $peterBlock

if (-not [string]::IsNullOrWhiteSpace($RuntimeResourceRoot)) {
    $RuntimeResourceRoot = (Resolve-Path -LiteralPath $RuntimeResourceRoot).Path
    foreach ($relativePath in @('ItemInfo.txt', 'script\MisScript\NpcScript01.lua')) {
        $sourcePath = Join-Path $serverRoot $relativePath
        $destinationPath = Join-Path $RuntimeResourceRoot $relativePath
        $destinationDirectory = Split-Path -Parent $destinationPath
        if (-not (Test-Path -LiteralPath $destinationDirectory -PathType Container)) {
            New-Item -ItemType Directory -Path $destinationDirectory -Force | Out-Null
        }
        Copy-Item -LiteralPath $sourcePath -Destination $destinationPath -Force
    }
}

foreach ($category in $mallCategories) {
    Write-Host "$($category.Name): $($stock[$category.Name].Count) items"
}
Write-Host "Senna: $($sennaStock.Count) Leveling/Forging/Tickets items; Fairy: $($stock.Fairy.Count) items for Mirriam"
Write-Host "Distinct Mall item IDs priced at 1 Gold: $($mallIds.Count)"
$priceUpdates | Format-Table -AutoSize
Write-Host "NPC script blocks: $($scriptUpdates -join ', ')"
