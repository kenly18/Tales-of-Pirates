param(
    [string]$CandidateRoot,
    [string]$RuntimeResourceRoot
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$vendorDir = $PSScriptRoot
$goLiveDir = Split-Path -Parent $vendorDir
$repoRoot = Split-Path -Parent (Split-Path -Parent $goLiveDir)
if ([string]::IsNullOrWhiteSpace($CandidateRoot)) {
    $CandidateRoot = Join-Path $repoRoot 'vendor/candidate-sources/mothannakhzaleh-talesofpirate-dx9'
}
$CandidateRoot = (Resolve-Path -LiteralPath $CandidateRoot).Path
$catalogPath = Join-Path $goLiveDir 'apparel-selection/catalog.csv'
$stockCsvPath = Join-Path $vendorDir 'npc-stock.csv'

$catalog = @(Import-Csv -LiteralPath $catalogPath)
$classes = @('Lance', 'Carsise', 'Phyllis', 'Ami')
$weaponSections = @('Single-Handed', 'Greatsword', 'Firearm', 'Bow', 'Staff', 'Dagger')
$npcFunctions = @{ Lance = 'gl_lance_shop'; Carsise = 'gl_cars_shop'; Phyllis = 'gl_phyl_shop'; Ami = 'gl_ami_shop' }
$stock = [System.Collections.Generic.List[object]]::new()
$vendorPages = @{}

foreach ($className in $classes) {
    $classItems = @(
        $catalog |
            Where-Object { ($_.mall_section -split ',\s*') -contains $className } |
            Sort-Object { [int]$_.item_id } -Unique
    )
    $body = @($classItems | Where-Object { $_.item_type -ne 'Hair' } | Sort-Object { [int]$_.item_id })
    $hair = @($classItems | Where-Object { $_.item_type -eq 'Hair' } | Sort-Object { [int]$_.item_id })
    $equipTab = @($body | Select-Object -First 120)
    $otherTab = @(@($body | Select-Object -Skip 120) + $hair | Sort-Object { [int]$_.item_id })

    if ($equipTab.Count -gt 120 -or $otherTab.Count -gt 120) {
        throw "$className stock exceeds the game's 120-item shop category limit."
    }
    $vendorPages[$className] = @{ Equip = $equipTab; Other = $otherTab }

    foreach ($row in $equipTab) {
        $stock.Add([pscustomobject]@{
            npc = "$className Apparel Seller"; shop_tab = 'Equip'; item_id = $row.item_id
            item_name = $row.item_name; item_type = $row.item_type; mall_section = $row.mall_section
            price_gold = 0; missing_client_files = $row.missing_client_files
        })
    }
    foreach ($row in $otherTab) {
        $stock.Add([pscustomobject]@{
            npc = "$className Apparel Seller"; shop_tab = 'Other'; item_id = $row.item_id
            item_name = $row.item_name; item_type = $row.item_type; mall_section = $row.mall_section
            price_gold = 0; missing_client_files = $row.missing_client_files
        })
    }
}

$weapons = @(
    $catalog |
        Where-Object { @($_.mall_section -split ',\s*' | Where-Object { $_ -in $weaponSections }).Count -gt 0 } |
        Sort-Object { [int]$_.item_id } -Unique
)
if ($weapons.Count -gt 120) {
    throw "Weapon stock has $($weapons.Count) items; one category supports at most 120."
}
foreach ($row in $weapons) {
    $stock.Add([pscustomobject]@{
        npc = 'Weapons Seller'; shop_tab = 'Weapon'; item_id = $row.item_id
        item_name = $row.item_name; item_type = $row.item_type; mall_section = $row.mall_section
        price_gold = 0; missing_client_files = $row.missing_client_files
    })
}

if ($stock.Count -eq 0) { throw 'The apparel catalog produced an empty vendor list.' }
$stock | Export-Csv -LiteralPath $stockCsvPath -NoTypeInformation -Encoding utf8
$selectedIds = [System.Collections.Generic.HashSet[int]]::new()
foreach ($row in $stock) { [void]$selectedIds.Add([int]$row.item_id) }

function Set-StockPricesToZero([string]$path, [System.Collections.Generic.HashSet[int]]$ids) {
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
        $priceStart = -1
        $priceEnd = -1
        if ($firstTab -gt $lineStart) {
            $idText = [System.Text.Encoding]::ASCII.GetString($bytes, $lineStart, $firstTab - $lineStart)
            if ([int]::TryParse($idText, [ref]$itemId) -and $ids.Contains($itemId)) {
                $tabCount = 0
                for ($i = $firstTab; $i -lt $lineEnd; $i++) {
                    if ($bytes[$i] -eq 9) {
                        $tabCount++
                        if ($tabCount -eq 22) { $priceStart = $i + 1 }
                        elseif ($tabCount -eq 23) { $priceEnd = $i; break }
                    }
                }
                if ($priceStart -lt 0 -or $priceEnd -lt $priceStart) {
                    throw "Could not locate the SELLING PRICE column for item $itemId in $path."
                }
                [void]$found.Add($itemId)
                $oldPrice = [System.Text.Encoding]::ASCII.GetString($bytes, $priceStart, $priceEnd - $priceStart)
                if ($oldPrice -ne '0') { $changed++ }
                $output.Write($bytes, $lineStart, $priceStart - $lineStart)
                $output.WriteByte(48)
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
        throw "ItemInfo table $path is missing stock item IDs: $($missing -join ', ')"
    }
    [System.IO.File]::WriteAllBytes($path, $output.ToArray())
    $output.Dispose()
    return [pscustomobject]@{ Path = $path; ItemRows = $found.Count; PricesChanged = $changed }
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

function Append-AsciiBlock([string]$path, [string]$marker, [string]$body) {
    $existing = [System.IO.File]::ReadAllBytes($path)
    $markerBytes = [System.Text.Encoding]::ASCII.GetBytes($marker)
    $endMarker = $marker -replace 'BEGIN', 'END'
    $endBytes = [System.Text.Encoding]::ASCII.GetBytes($endMarker)
    $replacementBytes = [System.Text.Encoding]::ASCII.GetBytes($body.TrimEnd("`r", "`n"))
    $start = Find-ByteSequence $existing $markerBytes
    $stream = [System.IO.MemoryStream]::new()
    try {
        if ($start -ge 0) {
            $endStart = Find-ByteSequence $existing $endBytes ($start + $markerBytes.Length)
            if ($endStart -lt 0) { throw "Found $marker without matching $endMarker in $path." }
            $stream.Write($existing, 0, $start)
            $stream.Write($replacementBytes, 0, $replacementBytes.Length)
            $suffixStart = $endStart + $endBytes.Length
            $stream.Write($existing, $suffixStart, $existing.Length - $suffixStart)
            [System.IO.File]::WriteAllBytes($path, $stream.ToArray())
            return 'updated'
        }

        $stream.Write($existing, 0, $existing.Length)
        if ($existing.Length -gt 0 -and $existing[$existing.Length - 1] -ne 10) {
            $stream.Write([byte[]](13, 10), 0, 2)
        }
        $stream.Write($replacementBytes, 0, $replacementBytes.Length)
        [System.IO.File]::WriteAllBytes($path, $stream.ToArray())
        return 'added'
    }
    finally { $stream.Dispose() }
}

function Format-LuaArray([object[]]$rows) {
    $ids = @($rows | ForEach-Object { [int]$_.item_id })
    $lines = [System.Collections.Generic.List[string]]::new()
    for ($i = 0; $i -lt $ids.Count; $i += 15) {
        $last = [Math]::Min($i + 14, $ids.Count - 1)
        $slice = @($ids[$i..$last] | ForEach-Object { [string]$_ })
        $lines.Add('        ' + ($slice -join ', '))
    }
    return "{`r`n$($lines -join ",`r`n")`r`n    }"
}

$lua = [System.Text.StringBuilder]::new()
[void]$lua.AppendLine('-- BEGIN GO-LIVE APPAREL VENDORS (generated by apply-vendors.ps1)')
[void]$lua.AppendLine('local go_live_vendor_stock = {')
foreach ($className in $classes) {
    $key = $className.ToLowerInvariant()
    [void]$lua.AppendLine("    ${key}_equip = $(Format-LuaArray $vendorPages[$className].Equip),")
    [void]$lua.AppendLine("    ${key}_other = $(Format-LuaArray $vendorPages[$className].Other),")
}
[void]$lua.AppendLine("    weapons = $(Format-LuaArray $weapons)")
[void]$lua.AppendLine('}')
[void]$lua.AppendLine('')
foreach ($className in $classes) {
    $key = $className.ToLowerInvariant()
    [void]$lua.AppendLine("local function go_live_${key}_apparel()")
    [void]$lua.AppendLine("    Talk(1, `"$($className): Apparel for your class. Everything is free.`")")
    [void]$lua.AppendLine('    Text(1, "Browse apparel", BuyPage)')
    [void]$lua.AppendLine('    InitTrade()')
    [void]$lua.AppendLine("    for _, id in ipairs(go_live_vendor_stock.${key}_equip) do Defence(id) end")
    [void]$lua.AppendLine("    for _, id in ipairs(go_live_vendor_stock.${key}_other) do Other(id) end")
    [void]$lua.AppendLine('end')
    [void]$lua.AppendLine('')
}
[void]$lua.AppendLine('local function go_live_weapons_apparel()')
[void]$lua.AppendLine('    Talk(1, "Weapons Seller: All weapon apparel is free.")')
[void]$lua.AppendLine('    Text(1, "Browse all weapon apparel", BuyPage)')
[void]$lua.AppendLine('    InitTrade()')
[void]$lua.AppendLine('    for _, id in ipairs(go_live_vendor_stock.weapons) do Weapon(id) end')
[void]$lua.AppendLine('end')
[void]$lua.AppendLine('')
foreach ($className in $classes) {
    $key = $className.ToLowerInvariant()
    [void]$lua.AppendLine("function $($npcFunctions[$className])() go_live_${key}_apparel() end")
}
[void]$lua.AppendLine('function gl_weap_shop() go_live_weapons_apparel() end')
[void]$lua.AppendLine('-- END GO-LIVE APPAREL VENDORS')
$luaBlock = $lua.ToString()

$npcRows = @(
    "153`tLance's Apparel Seller`t1`t20`t0`t226000,275800`t226000,275800`t180`tArgent City`t1`t0`tgl_lance_shop`t0",
    "156`tCarsise's Apparel Seller`t1`t17`t0`t226500,275800`t226500,275800`t180`tArgent City`t1`t0`tgl_cars_shop`t0",
    "154`tPhyllis's Apparel Seller`t1`t18`t0`t227000,275800`t227000,275800`t180`tArgent City`t1`t0`tgl_phyl_shop`t0",
    "155`tAmi's Apparel Seller`t1`t19`t0`t227500,275800`t227500,275800`t180`tArgent City`t1`t0`tgl_ami_shop`t0",
    "157`tWeapons Seller - All Weapons`t1`t13`t0`t228000,275800`t228000,275800`t180`tArgent City`t1`t0`tgl_weap_shop`t0"
) -join "`r`n"
$npcBlock = "`r`n// BEGIN GO-LIVE APPAREL VENDORS (generated by apply-vendors.ps1)`r`n$npcRows`r`n// END GO-LIVE APPAREL VENDORS`r`n"

$serverRoot = Join-Path $CandidateRoot 'server/GameServer/resource'
$clientItemInfo = Join-Path $CandidateRoot 'Client/scripts/table/iteminfo.txt'
$clientServerSet = Join-Path $CandidateRoot 'Client/scripts/table/serverset.txt'
$serverNpc = Join-Path $serverRoot 'garner/garnernpc.txt'
$serverScript = Join-Path $serverRoot 'script/MisScript/NpcScript08.lua'

foreach ($requiredPath in @(
    (Join-Path $serverRoot 'ItemInfo.txt'), $serverNpc, $serverScript, $clientItemInfo, $clientServerSet
)) {
    if (-not (Test-Path -LiteralPath $requiredPath -PathType Leaf)) {
        throw "Required candidate resource not found: $requiredPath"
    }
}

$changedFiles = @()
$changedFiles += Set-StockPricesToZero (Join-Path $serverRoot 'ItemInfo.txt') $selectedIds
$changedFiles += Set-StockPricesToZero $clientItemInfo $selectedIds
$serverSetText = @(
    "//Number`tGroup Name`tAffiliated Region`tGate Address 01`tGate Address 2`tGate Address 3`tGate Address 4`tGate Address 5",
    "1`tLocal`tDevelopment`t127.0.0.1`t0`t0`t0`t0"
) -join "`r`n"
[System.IO.File]::WriteAllText($clientServerSet, $serverSetText + "`r`n", [System.Text.Encoding]::ASCII)
$scriptStatus = Append-AsciiBlock $serverScript '-- BEGIN GO-LIVE APPAREL VENDORS' $luaBlock
$npcStatus = Append-AsciiBlock $serverNpc '// BEGIN GO-LIVE APPAREL VENDORS' $npcBlock
if (-not [string]::IsNullOrWhiteSpace($RuntimeResourceRoot)) {
    $RuntimeResourceRoot = (Resolve-Path -LiteralPath $RuntimeResourceRoot).Path
    foreach ($relativePath in @(
        'ItemInfo.txt', 'garner/garnernpc.txt', 'script/MisScript/NpcScript08.lua'
    )) {
        $sourcePath = Join-Path $serverRoot $relativePath
        $destinationPath = Join-Path $RuntimeResourceRoot $relativePath
        $destinationDirectory = Split-Path -Parent $destinationPath
        if (-not (Test-Path -LiteralPath $destinationDirectory -PathType Container)) {
            New-Item -ItemType Directory -Path $destinationDirectory -Force | Out-Null
        }
        Copy-Item -LiteralPath $sourcePath -Destination $destinationPath -Force
    }
}

Write-Host "Vendor stock rows: $($stock.Count)"
Write-Host "Weapons seller items: $($weapons.Count) (one NPC)"
foreach ($className in $classes) {
    $pages = $vendorPages[$className]
    Write-Host "$($className): $($pages.Equip.Count) Equip + $($pages.Other.Count) Other = $($pages.Equip.Count + $pages.Other.Count) items"
}
Write-Host "NPC map block: $npcStatus; NPC script block: $scriptStatus"
Write-Host 'Client server list: one localhost entry'
$changedFiles | Format-Table -AutoSize
