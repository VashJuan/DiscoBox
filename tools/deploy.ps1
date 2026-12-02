# SPDX-FileCopyrightText: 2026 John Cornelison for Vashon Software
# SPDX-License-Identifier: MIT

<#
.SYNOPSIS
Put the show on the board with one theme's songs & sounds.

.DESCRIPTION
1. Removes sounds on the board that the new theme doesn't use (so it fits).
2. Copies the theme's songs (those in sounds\<theme>\playlist.txt), its WAV
   chimes and the playlist to the board's \sounds\. -SongsFrom takes the songs
   and playlist from another theme (e.g. before a theme's songs are cut);
   -MaxSongs keeps only the playlist's first songs, to make room.
3. Copies the code, themes\ and lib\ (only files that changed).
4. Sets theme = "<theme>" in the board's config.py.
The board restarts by itself after the copy.

.EXAMPLE
pwsh tools\deploy.ps1 -Theme halloween
pwsh tools\deploy.ps1 -Theme generic -Drive J:
pwsh tools\deploy.ps1 -Theme halloween -SongsFrom generic -MaxSongs 26
#>
param(
    [Parameter(Mandatory)] [string] $Theme,
    [string] $Drive = "I:",
    [string] $SongsFrom = $Theme,
    [int] $MaxSongs = 0
)
$ErrorActionPreference = "Stop"

$repo = Split-Path $PSScriptRoot
$board = "$Drive\"
$themeSounds = Join-Path $repo "sounds\$Theme"
$songSounds = Join-Path $repo "sounds\$SongsFrom"
$playlistFile = Join-Path $songSounds "playlist.txt"

if (-not (Test-Path (Join-Path $board "boot_out.txt"))) {
    throw "No CircuitPython board at $Drive (no boot_out.txt). Plug it in, or give -Drive."
}
if (-not (Test-Path (Join-Path $repo "themes\$Theme.py"))) {
    throw "No theme '$Theme' (themes\$Theme.py)."
}
if (-not (Test-Path $playlistFile)) {
    throw "No $playlistFile. Cut the clips first: python tools\make_clips.py --theme $SongsFrom"
}
$songs = @(Get-Content $playlistFile | ForEach-Object { $_.Trim() } |
    Where-Object { $_ -and -not $_.StartsWith("#") })
if ($songs.Count -eq 0) { throw "$playlistFile lists no songs." }
if ($MaxSongs -gt 0) { $songs = @($songs | Select-Object -First $MaxSongs) }
$missing = @($songs | Where-Object { -not (Test-Path (Join-Path $songSounds $_)) })
if ($missing) { throw "Songs in the playlist but not in ${songSounds}: $($missing -join ', ')" }

# board name -> file on the PC
$source = [ordered]@{}
foreach ($name in $songs) { $source[$name] = Join-Path $songSounds $name }
# the board's playlist, built in the git-ignored build\ (not %TEMP%, so nothing is left behind)
New-Item -ItemType Directory -Force (Join-Path $repo "build") | Out-Null
$source["playlist.txt"] = Join-Path $repo "build\playlist.txt"
Set-Content $source["playlist.txt"] $songs
Get-ChildItem $themeSounds -Filter *.wav | ForEach-Object { $source[$_.Name] = $_.FullName }
$wanted = @($source.Keys)
$boardSounds = Join-Path $board "sounds"
New-Item -ItemType Directory -Force $boardSounds | Out-Null

if (Test-Path (Join-Path $board "code.py")) {
    Write-Warning "code.py is on the board, so it runs instead of main.py. Delete it for the show."
}

# 1. make room: remove what the new theme doesn't use
Get-ChildItem $boardSounds -File | Where-Object { $_.Name -notin $wanted } | ForEach-Object {
    Write-Host "remove sounds\$($_.Name)"
    Remove-Item $_.FullName
}

function Copy-IfChanged($from, $to) {
    $old = Get-Item $to -ErrorAction SilentlyContinue
    $new = Get-Item $from
    if ($old -and $old.Length -eq $new.Length -and
        (Get-FileHash $old).Hash -eq (Get-FileHash $new).Hash) { return }
    Write-Host "copy $($new.Name)"
    Copy-Item $from $to
}

# 2. the theme's sounds
$needKB = [int](($source.Values | ForEach-Object { (Get-Item $_).Length } |
    Measure-Object -Sum).Sum / 1KB)
$freeKB = [int]((Get-PSDrive $Drive.TrimEnd(":")).Free / 1KB)
Write-Host "Theme $Theme`: $($songs.Count) songs from $SongsFrom, $needKB KB of sounds; $freeKB KB free on the board"
foreach ($name in $wanted) {
    Copy-IfChanged $source[$name] (Join-Path $boardSounds $name)
}

# 3. code, themes & libraries
# main.py & config.py stay source (deploy edits config.py on the board). The
# other modules go as precompiled .mpy: compiling .py on the board needs RAM
# the show doesn't have (MemoryError importing creak.py, 2026-11-05).
# mpy-cross must match the board's CircuitPython (10.3.2):
# https://adafruit-circuit-python.s3.amazonaws.com/bin/mpy-cross/windows/
$code = "main.py", "config.py"
$modules = "sensors", "lights", "prop_servo", "sound", "creak", "whistle"
$mpyCross = Join-Path $PSScriptRoot "bin\mpy-cross.exe"
if (-not (Test-Path $mpyCross)) { throw "No $mpyCross. Download mpy-cross 10.3.2 for Windows to there." }
# A different major version can't load the .mpy files; a different minor or
# patch usually can, but say so
$boardVersion = [regex]::Match((Get-Content (Join-Path $board "boot_out.txt") -First 1), 'CircuitPython (\d+)\.(\d+)\.(\d+)')
$crossVersion = [regex]::Match((& $mpyCross --version), 'CircuitPython (\d+)\.(\d+)\.(\d+)')
if ($boardVersion.Success -and $crossVersion.Success) {
    $b = $boardVersion.Groups[1].Value; $c = $crossVersion.Groups[1].Value
    if ($b -ne $c) {
        throw "Board runs CircuitPython $($boardVersion.Value -replace 'CircuitPython '), mpy-cross is $($crossVersion.Value -replace 'CircuitPython '). Update the firmware (README, Updating Circuit Python) or mpy-cross."
    }
    if ($boardVersion.Value -ne $crossVersion.Value) {
        Write-Warning "Board runs $($boardVersion.Value), mpy-cross is $($crossVersion.Value). Fine within one major version, but update the firmware to match."
    }
}
foreach ($name in $code) { Copy-IfChanged (Join-Path $repo $name) (Join-Path $board $name) }
$build = Join-Path $repo "build"
New-Item -ItemType Directory -Force $build | Out-Null
foreach ($name in $modules) {
    $mpy = Join-Path $build "$name.mpy"
    & $mpyCross -o $mpy (Join-Path $repo "$name.py")
    if ($LASTEXITCODE) { throw "mpy-cross failed on $name.py" }
    # a .py on the board is found before the .mpy, so remove it
    $oldPy = Join-Path $board "$name.py"
    if (Test-Path $oldPy) { Write-Host "remove $name.py"; Remove-Item $oldPy }
    Copy-IfChanged $mpy (Join-Path $board "$name.mpy")
}
New-Item -ItemType Directory -Force (Join-Path $board "themes") | Out-Null
Get-ChildItem (Join-Path $repo "themes") -Filter *.py | ForEach-Object {
    Copy-IfChanged $_.FullName (Join-Path $board "themes\$($_.Name)")
}
Get-ChildItem (Join-Path $repo "lib") -Recurse -File | ForEach-Object {
    $to = Join-Path $board ($_.FullName.Substring($repo.Length + 1))
    New-Item -ItemType Directory -Force (Split-Path $to) | Out-Null
    Copy-IfChanged $_.FullName $to
}

# 4. pick the theme
$config = Join-Path $board "config.py"
$text = Get-Content $config -Raw
$text = $text -replace '(?m)^theme = ".*?"', "theme = `"$Theme`""
Set-Content $config $text -NoNewline
Write-Host "Board set to theme $Theme. Free: $([int]((Get-PSDrive $Drive.TrimEnd(':')).Free / 1KB)) KB"
