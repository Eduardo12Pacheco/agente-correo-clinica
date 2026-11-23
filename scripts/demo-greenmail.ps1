# PowerShell twin of scripts/demo-greenmail.sh (S3, D41).
param([switch]$Stop)
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
Set-Location $Root
$Project = "agente-correo-clinica"
$ComposeFile = "compose.dev.yml"

if ($Stop) {
    docker compose -p $Project -f $ComposeFile down -v | Out-Null
    Write-Host "GreenMail demo stopped."
    exit 0
}

$env:CLINIC_MAIL_IMAP_PASSWORD = "citas-secret"
$env:CLINIC_MAIL_SMTP_PASSWORD = "citas-secret"

docker compose -p $Project -f $ComposeFile up -d
Write-Host "Waiting for GreenMail readiness..."
for ($i = 0; $i -lt 60; $i++) {
    try {
        Invoke-WebRequest -UseBasicParsing -Uri "http://127.0.0.1:23080/api/service/readiness" | Out-Null
        break
    } catch {
        Start-Sleep -Seconds 1
    }
}

uv run clinic-mail mail accounts add --id imap-local --kind imap --host 127.0.0.1 `
    --imap-port 23993 --smtp-port 23465 --security ssl --no-verify-certs `
    --user citas

uv run python -c @"
import ssl, smtplib
from pathlib import Path
context = ssl._create_unverified_context()
for name in ('A01', 'A05', 'H01'):
    raw = (Path('corpus') / 'eml' / f'{name}.eml').read_bytes()
    with smtplib.SMTP_SSL('127.0.0.1', 23465, context=context, timeout=30) as client:
        client.login('citas', 'citas-secret')
        client.sendmail('citas@ceibo-dental.example', ['citas@ceibo-dental.example'], raw)
print('sent A01, A05 and H01 to citas@ceibo-dental.example')
"@

uv run clinic-mail process --account imap-local --model fake
Write-Host "Replies are readable over IMAPS (127.0.0.1:23993) as paciente1@paciente.example."
Write-Host "Run '$PSCommandPath -Stop' to remove the demo containers."
