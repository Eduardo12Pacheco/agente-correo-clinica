# Smoke-test a PyInstaller clinic-mail bundle on Windows (T22, S68).
#
# Usage: scripts/smoke_bundle.ps1 -BundleDir dist\clinic-mail
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$BundleDir
)

$ErrorActionPreference = "Stop"
$Bin = Join-Path $BundleDir "clinic-mail.exe"
if (-not (Test-Path $Bin)) {
    Write-Host "error: executable not found: $Bin" -ForegroundColor Red
    exit 2
}

$RepoRoot = Split-Path -Parent $PSScriptRoot
$WorkDir = Join-Path ([System.IO.Path]::GetTempPath()) ("clinic-mail-smoke-" + [guid]::NewGuid())
New-Item -ItemType Directory -Force -Path $WorkDir | Out-Null
$Server = $null

try {
    $env:CLINIC_HOME = Join-Path $WorkDir "home"
    $env:CLINIC_ADMIN_PASSWORD = "smoke-demo-password"
    $env:CLINIC_LLM_PROVIDER = "fake"
    $env:CLINIC_EMBED_PROVIDER = "fake"
    $env:CLINIC_API_PORT = "23090"

    function Invoke-Step {
        param([string[]]$Command)
        Write-Host ("== " + ($Command -join " "))
        & $Command[0] $Command[1..($Command.Length - 1)]
        if ($LASTEXITCODE -ne 0) {
            throw "command failed with exit code ${LASTEXITCODE}: $($Command -join ' ')"
        }
    }

    Invoke-Step @($Bin, "version")
    Write-Host "== $Bin doctor --offline --json"
    $doctor = & $Bin doctor --offline --json | Out-String
    if ($LASTEXITCODE -ne 0) { throw "doctor failed" }
    $doctor | Set-Content -Path (Join-Path $WorkDir "doctor.json") -Encoding UTF8
    if (-not ($doctor -match '"vector_index"')) { throw "doctor has no vector_index check" }
    if (-not ($doctor -match 'sqlite-vec')) { throw "sqlite-vec is not active in this bundle" }
    Write-Host "vector index: sqlite-vec"

    Invoke-Step @($Bin, "seed", "--demo-users")
    Invoke-Step @($Bin, "kb", "index", "--embed", "fake")
    Invoke-Step @($Bin, "corpus", "verify")

    Write-Host "== $Bin eval --model fake --only SC-001 --no-gate"
    $eval = & $Bin eval --model fake --only SC-001 --no-gate `
        --report (Join-Path $WorkDir "eval.json") 2>&1 | Out-String
    $eval | Write-Host
    if ($LASTEXITCODE -ne 0) { throw "eval failed" }
    if (-not ($eval -match '1/1')) { throw "SC-001 did not pass in the bundle" }

    Invoke-Step @($Bin, "chat", "--model", "fake", "--script", "tests\fixtures\smoke.txt")

    Write-Host "== $Bin serve --port 23090 --model fake"
    $Server = Start-Process -FilePath $Bin `
        -ArgumentList @("serve", "--port", "23090", "--model", "fake") `
        -PassThru -RedirectStandardOutput (Join-Path $WorkDir "serve.log") `
        -RedirectStandardError (Join-Path $WorkDir "serve.err") -NoNewWindow
    $health = $null
    for ($attempt = 0; $attempt -lt 100; $attempt++) {
        try {
            $health = Invoke-RestMethod -Uri "http://127.0.0.1:23090/api/v1/health" `
                -TimeoutSec 2 -UseBasicParsing
            break
        }
        catch {
            if ($Server.HasExited) { break }
            Start-Sleep -Milliseconds 300
        }
    }
    if (-not $health) {
        Get-Content (Join-Path $WorkDir "serve.log") -ErrorAction SilentlyContinue | Write-Host
        Get-Content (Join-Path $WorkDir "serve.err") -ErrorAction SilentlyContinue | Write-Host
        throw "the server did not answer /api/v1/health"
    }
    $index = Invoke-WebRequest -Uri "http://127.0.0.1:23090/" -UseBasicParsing
    if ($index.Content -notmatch "Ceibo Dental") { throw "the built UI was not served" }
    Write-Host "ui: served"
    Write-Host "Bundle smoke test passed: $BundleDir"
}
finally {
    if ($Server -and -not $Server.HasExited) {
        Stop-Process -Id $Server.Id -Force
        $Server.WaitForExit()
    }
    if (Test-Path $WorkDir) { Remove-Item -Recurse -Force $WorkDir }
}
