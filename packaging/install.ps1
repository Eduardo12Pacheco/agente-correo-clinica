# Install clinic-mail on Windows from a GitHub release (S70).
#
# Usage:
#   install.ps1 [-Version VERSION] [-BaseUrl URL] [-Check] [-Uninstall] [-Yes]
#
# Windows twin of install.sh: verifies SHA256SUMS, installs into
# %LOCALAPPDATA%\agente-correo-clinica\<version>, writes a .cmd shim in the
# launcher directory and adds it to the user PATH. Never needs administrator rights.
[CmdletBinding()]
param(
    [string]$Version = "",
    [string]$BaseUrl = "",
    [switch]$Check,
    [switch]$Uninstall,
    [switch]$Yes
)

$ErrorActionPreference = "Stop"
$Repo = "Eduardo12Pacheco/agente-correo-clinica"
$App = "agente-correo-clinica"
$Bin = "clinic-mail"
$DefaultBase = "https://github.com/$Repo/releases/download"
$InstallRoot = Join-Path $env:LOCALAPPDATA $App
$BinDir = Join-Path $InstallRoot "bin"
$Shim = Join-Path $BinDir "$Bin.cmd"

function Write-Info([string]$Message) { Write-Host $Message }
function Write-Warn([string]$Message) { Write-Warning $Message }
function Fail([string]$Message) {
    Write-Host "error: $Message" -ForegroundColor Red
    exit 1
}

function Test-Prerequisites {
    $failed = $false
    foreach ($command in @("Invoke-WebRequest", "Expand-Archive", "Get-FileHash")) {
        if (Get-Command $command -ErrorAction SilentlyContinue) {
            Write-Info "$command`: ok"
        }
        else {
            Write-Info "$command`: missing"
            $failed = $true
        }
    }
    Write-Info "platform: windows-x64"
    try {
        New-Item -ItemType Directory -Force -Path $BinDir | Out-Null
        $probe = Join-Path $BinDir ".installer-write-test"
        Set-Content -Path $probe -Value "ok" -Encoding ASCII
        Remove-Item -Force $probe
        Write-Info "install dir: ok ($InstallRoot)"
    }
    catch {
        Write-Info "install dir: not writable ($InstallRoot)"
        $failed = $true
    }
    if (-not $failed) {
        Write-Info "All prerequisites are available."
        return $true
    }
    return $false
}

if ($Check) {
    if (Test-Prerequisites) { exit 0 }
    Fail "some prerequisites are missing"
}

if ($Uninstall) {
    if (Test-Path $Shim) { Remove-Item -Force $Shim }
    if (Test-Path $InstallRoot) { Remove-Item -Recurse -Force $InstallRoot }
    Write-Info "Uninstalled clinic-mail ($InstallRoot)."
    exit 0
}

if (-not (Test-Prerequisites)) { Fail "some prerequisites are missing" }

if ([string]::IsNullOrWhiteSpace($Version)) {
    $headers = @{}
    if ($env:GH_TOKEN) { $headers["Authorization"] = "Bearer $($env:GH_TOKEN)" }
    try {
        $release = Invoke-RestMethod -Uri "https://api.github.com/repos/$Repo/releases/latest" `
            -Headers $headers -UseBasicParsing
        $Version = "$($release.tag_name)".TrimStart("v")
    }
    catch {
        Fail "could not resolve the latest release; pass -Version"
    }
}
if ([string]::IsNullOrWhiteSpace($Version)) { Fail "could not determine the latest version" }
$Version = $Version.TrimStart("v")
$Tag = "v$Version"
if ([string]::IsNullOrWhiteSpace($BaseUrl)) {
    $BaseUrl = "$DefaultBase/$Tag"
}
$BaseUrl = $BaseUrl.TrimEnd("/")
$Asset = "$Bin-$Version-windows-x64.zip"

if (Test-Path (Join-Path $InstallRoot "$Version\$Bin.exe")) {
    Write-Info "clinic-mail $Version already installed at $(Join-Path $InstallRoot $Version)"
    exit 0
}

$workDir = Join-Path ([System.IO.Path]::GetTempPath()) ("clinic-mail-install-" + [guid]::NewGuid())
New-Item -ItemType Directory -Force -Path $workDir | Out-Null
try {
    Write-Info "Downloading $Asset from $BaseUrl"
    Invoke-WebRequest -Uri "$BaseUrl/$Asset" -OutFile (Join-Path $workDir $Asset) -UseBasicParsing
    Invoke-WebRequest -Uri "$BaseUrl/SHA256SUMS" -OutFile (Join-Path $workDir "SHA256SUMS") `
        -UseBasicParsing

    $expected = $null
    foreach ($line in Get-Content (Join-Path $workDir "SHA256SUMS")) {
        $parts = $line -split "\s+", 2
        if ($parts.Count -eq 2) {
            $name = $parts[1].TrimStart("*")
            if ($name -eq $Asset) { $expected = $parts[0].ToLower(); break }
        }
    }
    if (-not $expected) { Fail "checksum for $Asset not found in SHA256SUMS" }
    $actual = (Get-FileHash -Algorithm SHA256 (Join-Path $workDir $Asset)).Hash.ToLower()
    if ($expected -ne $actual) {
        Fail "checksum verification failed for $Asset (expected $expected, got $actual)"
    }

    $extract = Join-Path $workDir "extract"
    Expand-Archive -Path (Join-Path $workDir $Asset) -DestinationPath $extract -Force
    $executable = Get-ChildItem -Path $extract -Recurse -Filter "$Bin.exe" |
        Select-Object -First 1
    if (-not $executable) { Fail "the archive does not contain $Bin.exe" }
    $target = Join-Path $InstallRoot $Version
    if (Test-Path $target) { Remove-Item -Recurse -Force $target }
    New-Item -ItemType Directory -Force -Path $target | Out-Null
    Copy-Item -Path (Join-Path $executable.DirectoryName "*") -Destination $target -Recurse -Force

    New-Item -ItemType Directory -Force -Path $BinDir | Out-Null
    $shimBody = "@echo off`r`n`"$target\$Bin.exe`" %*`r`n"
    Set-Content -Path $Shim -Value $shimBody -Encoding ASCII -NoNewline

    $userPath = [Environment]::GetEnvironmentVariable("Path", "User")
    $entries = @()
    if ($userPath) { $entries = $userPath.Split(";") | Where-Object { $_ } }
    if ($entries -notcontains $BinDir) {
        $newPath = (@($entries) + $BinDir) -join ";"
        [Environment]::SetEnvironmentVariable("Path", $newPath, "User")
        Write-Warn "open a new terminal so PATH picks up $BinDir"
    }
    Write-Info "Installed clinic-mail $Version in $target"
    Write-Info "Launcher: $Shim"
    Write-Info "Next: $Bin doctor --offline && $Bin serve"
}
finally {
    if (Test-Path $workDir) { Remove-Item -Recurse -Force $workDir }
}
