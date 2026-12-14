# APRiftApart installer: puts RatchetRA, the Archipelago bridge and the apworld in place.
#
#   Install-APRiftApart.bat                       finds the game and Archipelago by itself, asks when it can't
#   Install-APRiftApart.ps1 -GameFolder <path> -ArchipelagoFolder <path> [-Yes]
#
# What it does, every step printed:
#   1. Finds the game folder (Steam libraries, Epic Games manifests, or asks) and checks RiftApart.exe is there.
#   2. Tells whether rivet_hook is installed (it is not part of this package).
#   3. Picks the helper DLL for the game's store: Epic or Steam.
#   4. Backs up every file it will replace into <game folder>\APRiftApart_backup\<date-time>\.
#   5. Copies the scripts, rando_give.dll and, when the game's rivet.toml lacks a setting the randomizer needs,
#      RatchetRA's rivet.toml.
#   6. Copies rac_rift_apart.apworld into Archipelago's custom_worlds folder.
# It never deletes anything, never touches the game's own files or your saves, and changes nothing while the game runs.
# (ASCII only: Windows PowerShell 5.1 reads a script without a byte order mark in the ANSI code page.)

[CmdletBinding()]
param(
    [string]$GameFolder = "",
    [string]$ArchipelagoFolder = "",
    [switch]$Yes
)

$ErrorActionPreference = "Stop"
$Here = Split-Path -Parent $MyInvocation.MyCommand.Path
$EpicExeSize = 106232784          # RiftApart.exe 3.630.1.0 from the Epic Games Store (epic\README.md)
$Script:Problems = @()

function Say([string]$text) { Write-Host $text }
function Step([string]$text) { Write-Host ""; Write-Host "== $text" -ForegroundColor Cyan }
function Warn([string]$text) { Write-Host "   ! $text" -ForegroundColor Yellow; $Script:Problems += $text }
function Fail([string]$text) { Write-Host ""; Write-Host "STOPPED: $text" -ForegroundColor Red; exit 1 }

function Ask-Folder([string]$what) {
    if ($Yes) { return "" }
    $answer = Read-Host "   Paste the path of $what (or press Enter to skip)"
    return $answer.Trim().Trim('"')
}

# ---- 1. the game folder ------------------------------------------------------------------------------------
function Find-SteamGame {
    $roots = @()
    foreach ($key in @("HKCU:\Software\Valve\Steam", "HKLM:\SOFTWARE\WOW6432Node\Valve\Steam", "HKLM:\SOFTWARE\Valve\Steam")) {
        try {
            $item = Get-ItemProperty -Path $key -ErrorAction Stop
            foreach ($name in @("SteamPath", "InstallPath")) {
                if ($item.$name) { $roots += ($item.$name -replace "/", "\") }
            }
        } catch {}
    }
    $libraries = @()
    foreach ($root in ($roots | Select-Object -Unique)) {
        $libraries += $root
        $vdf = Join-Path $root "steamapps\libraryfolders.vdf"
        if (Test-Path $vdf) {
            foreach ($line in Get-Content $vdf) {
                if ($line -match '"path"\s+"([^"]+)"') { $libraries += ($Matches[1] -replace "\\\\", "\") }
            }
        }
    }
    foreach ($lib in ($libraries | Select-Object -Unique)) {
        $candidate = Join-Path $lib "steamapps\common\Ratchet & Clank - Rift Apart"
        if (Test-Path (Join-Path $candidate "RiftApart.exe")) { return $candidate }
    }
    return ""
}

function Find-EpicGame {
    $manifests = Join-Path $env:ProgramData "Epic\EpicGamesLauncher\Data\Manifests"
    if (-not (Test-Path $manifests)) { return "" }
    foreach ($file in Get-ChildItem $manifests -Filter *.item) {
        try {
            $m = Get-Content $file.FullName -Raw | ConvertFrom-Json
            if ($m.LaunchExecutable -like "*RiftApart.exe" -and (Test-Path (Join-Path $m.InstallLocation "RiftApart.exe"))) {
                return $m.InstallLocation
            }
        } catch {}
    }
    return ""
}

# the usual install folders on every drive (when the stores' own records are missing or elsewhere)
function Find-CommonGame {
    $found = @()
    $roots = @($env:USERPROFILE)
    foreach ($d in Get-PSDrive -PSProvider FileSystem -ErrorAction SilentlyContinue) { $roots += $d.Root.TrimEnd("\") }
    foreach ($r in $roots) {
        foreach ($sub in @("Epic Games\RatchetClank", "Program Files\Epic Games\RatchetClank", "Games\Epic Games\RatchetClank",
                           "SteamLibrary\steamapps\common\Ratchet & Clank - Rift Apart",
                           "Program Files (x86)\Steam\steamapps\common\Ratchet & Clank - Rift Apart")) {
            $candidate = Join-Path $r $sub
            if (Test-Path (Join-Path $candidate "RiftApart.exe")) { $found += $candidate }
        }
    }
    return @($found | Select-Object -Unique)
}

Write-Host "APRiftApart installer (RatchetRA + Archipelago bridge)" -ForegroundColor Green
foreach ($need in @("GAME_FOLDER\scripts\08_ap_events.lua", "GAME_FOLDER\scripts\20_ap_bridge.lua", "GAME_FOLDER\rivet.toml", "helpers\steam\rando_give.dll",
                    "helpers\epic\rando_give.dll", "rac_rift_apart.apworld")) {
    if (-not (Test-Path (Join-Path $Here $need))) { Fail "this package is incomplete: $need is missing. Extract the whole zip first." }
}

Step "Finding the game"
if ($GameFolder -eq "") {
    $epic = Find-EpicGame
    $steam = Find-SteamGame
    $common = @()
    if ($epic -eq "" -and $steam -eq "") { $common = @(Find-CommonGame) }
    if ($epic -ne "" -and $steam -ne "") {
        Say "   Found two copies:"
        Say "     1. Epic:  $epic"
        Say "     2. Steam: $steam"
        $pick = if ($Yes) { "1" } else { Read-Host "   Install into which one? (1 or 2)" }
        $GameFolder = if ($pick.Trim() -eq "2") { $steam } else { $epic }
    } elseif ($epic -ne "") { $GameFolder = $epic }
    elseif ($steam -ne "") { $GameFolder = $steam }
    elseif ($common.Count -eq 1) { $GameFolder = $common[0] }
    elseif ($common.Count -gt 1) {
        Say "   Found more than one copy:"
        for ($i = 0; $i -lt $common.Count; $i++) { Say "     $($i + 1). $($common[$i])" }
        $pick = if ($Yes) { "1" } else { Read-Host "   Install into which one? (number)" }
        $n = 0; if (-not [int]::TryParse($pick.Trim(), [ref]$n) -or $n -lt 1 -or $n -gt $common.Count) { $n = 1 }
        $GameFolder = $common[$n - 1]
    }
    else {
        Say "   Not found in your Steam libraries or Epic Games installs."
        $GameFolder = Ask-Folder "the game folder (the one with RiftApart.exe)"
    }
}
if ($GameFolder -eq "") { Fail "no game folder given." }
$GameFolder = $GameFolder.TrimEnd("\")
$exe = Join-Path $GameFolder "RiftApart.exe"
if (-not (Test-Path $exe)) { Fail "RiftApart.exe is not in $GameFolder." }
Say "   $GameFolder"
foreach ($proc in @(Get-Process -Name RiftApart -ErrorAction SilentlyContinue)) {
    $running = $proc.Path
    if (-not $running -or $running -eq $exe) { Fail "the game is running. Close it and run the installer again." }
}

Step "Checking rivet_hook (not part of this package)"
if ((Test-Path (Join-Path $GameFolder "rivet_hook.dll")) -and (Test-Path (Join-Path $GameFolder "hid.dll"))) {
    Say "   rivet_hook is installed."
} else {
    Warn "rivet_hook is not installed. Get rivet_hook 2.0.1 from https://github.com/neptuwunium/rivet_hook/releases and copy hid.dll and rivet_hook.dll into the game folder (see the setup guide). Nothing runs without it."
}

Step "Picking the helper for your store"
$size = (Get-Item $exe).Length
if ($size -eq $EpicExeSize) {
    $store = "epic"; Say "   Epic Games Store exe (3.630.1.0)."
} else {
    $store = "steam"; Say "   Steam exe (or another build: the helper checks the exe itself and does nothing on one it doesn't know)."
}

# ---- what goes where -----------------------------------------------------------------------------------------
$copies = @()
foreach ($f in Get-ChildItem (Join-Path $Here "GAME_FOLDER\scripts") -Filter *.lua) {
    $copies += ,@($f.FullName, (Join-Path $GameFolder "scripts\$($f.Name)"))
}
foreach ($f in Get-ChildItem (Join-Path $Here "GAME_FOLDER\rando_companion") -File -ErrorAction SilentlyContinue) {
    $copies += ,@($f.FullName, (Join-Path $GameFolder "rando_companion\$($f.Name)"))
}
$copies += ,@((Join-Path $Here "helpers\$store\rando_give.dll"), (Join-Path $GameFolder "rando_give.dll"))

# rivet.toml: kept when it already has what the randomizer needs, otherwise RatchetRA's
function Get-TomlValue([string[]]$lines, [string]$section, [string]$key) {
    $in = $false
    foreach ($line in $lines) {
        $l = ($line -replace "#.*$", "").Trim()
        # rivet_hook rewrites TOML with double-quoted table and key names.
        if ($l -match '^\[(.+)\]$') { $in = ($Matches[1].Trim().Trim('"') -ceq $section); continue }
        if ($in -and $l -match '^([^=]+)=(.+)$' -and $Matches[1].Trim().Trim('"') -ceq $key) {
            return $Matches[2].Trim().Trim('"')
        }
    }
    return $null
}
$toml = Join-Path $GameFolder "rivet.toml"
$tomlReason = ""
if (-not (Test-Path $toml)) { $tomlReason = "there is none yet" }
else {
    $lines = Get-Content $toml
    $needs = @(@("overlay", "enabled", "true"), @("scripts", "enabled", "true"), @("bridge", "enabled", "true"),
               @("bridge", "pipe_name", "rivet_hook"), @("renderdoc", "enabled", "true"), @("renderdoc", "dll_path", "rando_give.dll"))
    foreach ($n in $needs) {
        $v = Get-TomlValue $lines $n[0] $n[1]
        if ($v -ne $n[2]) { $tomlReason = "[$($n[0])] $($n[1]) is not $($n[2])"; break }
    }
}
if ($tomlReason -ne "") { $copies += ,@((Join-Path $Here "GAME_FOLDER\rivet.toml"), $toml) }

# ---- 4. backup -----------------------------------------------------------------------------------------------
Step "Backing up the files this replaces"
$stamp = Get-Date -Format "yyyyMMdd-HHmmss"
$backup = Join-Path $GameFolder "APRiftApart_backup\$stamp"
$saved = 0
foreach ($c in $copies) {
    $target = $c[1]
    if (Test-Path $target) {
        if ((Get-FileHash $c[0]).Hash -eq (Get-FileHash $target).Hash) { continue }
        $rel = $target.Substring($GameFolder.Length + 1)
        $dest = Join-Path $backup $rel
        New-Item -ItemType Directory -Force -Path (Split-Path -Parent $dest) | Out-Null
        Copy-Item -LiteralPath $target -Destination $dest
        $saved++
    }
}
if ($saved -gt 0) { Say "   $saved file(s) saved to $backup" } else { Say "   nothing to back up (no file changes)." }

# ---- 5. game files -------------------------------------------------------------------------------------------
Step "Copying into the game folder"
$changed = 0
foreach ($c in $copies) {
    $target = $c[1]
    if ((Test-Path $target) -and (Get-FileHash $c[0]).Hash -eq (Get-FileHash $target).Hash) { continue }
    New-Item -ItemType Directory -Force -Path (Split-Path -Parent $target) | Out-Null
    Copy-Item -LiteralPath $c[0] -Destination $target -Force
    Say "   $($target.Substring($GameFolder.Length + 1))"
    $changed++
}
if ($changed -eq 0) { Say "   everything was already up to date." }
if ($tomlReason -eq "there is none yet") { Say "   rivet.toml: RatchetRA's (there was none)." }
elseif ($tomlReason -ne "") { Say "   rivet.toml replaced with RatchetRA's ($tomlReason). Your old one is in the backup: copy other rivet_hook mods' entries under [assets] paths back." }
else { Say "   rivet.toml kept (it already has the randomizer's settings)." }
$old = Join-Path $GameFolder "rando_companion\Start-Companion.bat"
if (Test-Path $old) { Say "   RatchetRA's companion (rando_companion\Start-Companion.bat) is no longer needed: the Archipelago client does its job. Don't run both." }

# ---- 6. the apworld ------------------------------------------------------------------------------------------
Step "Installing the apworld into Archipelago"
if ($ArchipelagoFolder -eq "") {
    foreach ($p in @((Join-Path $env:ProgramData "Archipelago"), "C:\Program Files\Archipelago", (Join-Path $env:LOCALAPPDATA "Archipelago"))) {
        if (Test-Path (Join-Path $p "ArchipelagoLauncher.exe")) { $ArchipelagoFolder = $p; break }
    }
    if ($ArchipelagoFolder -eq "") {
        Say "   Archipelago not found in its usual places."
        $ArchipelagoFolder = Ask-Folder "your Archipelago folder (the one with ArchipelagoLauncher.exe)"
    }
}
if ($ArchipelagoFolder -eq "") {
    Warn "the apworld was not installed: copy rac_rift_apart.apworld into Archipelago's custom_worlds folder yourself."
} else {
    $cw = Join-Path $ArchipelagoFolder "custom_worlds"
    New-Item -ItemType Directory -Force -Path $cw | Out-Null
    $dest = Join-Path $cw "rac_rift_apart.apworld"
    $src = Join-Path $Here "rac_rift_apart.apworld"
    if ((Test-Path $dest) -and (Get-FileHash $src).Hash -ne (Get-FileHash $dest).Hash) {
        New-Item -ItemType Directory -Force -Path $backup | Out-Null
        Copy-Item -LiteralPath $dest -Destination (Join-Path $backup "rac_rift_apart.apworld")
        Say "   the old apworld saved to $backup"
    }
    Copy-Item -LiteralPath $src -Destination $dest -Force
    Say "   $dest"
}

Write-Host ""
if ($Script:Problems.Count -gt 0) {
    Write-Host "Installed, with $($Script:Problems.Count) thing(s) to do yourself (see ! above)." -ForegroundColor Yellow
} else {
    Write-Host "Installed." -ForegroundColor Green
}
Say "Next: open 'Ratchet & Clank: Rift Apart Client' from the Archipelago Launcher, connect, start the game and choose New Game."
exit 0
