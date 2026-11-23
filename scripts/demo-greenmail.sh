#!/usr/bin/env bash
# End-to-end GreenMail demo: send three corpus emails, process them and show
# where the replies landed. The demo password is public and demo-only.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
PROJECT="agente-correo-clinica"
COMPOSE_FILE="compose.dev.yml"

cleanup() {
  docker compose -p "$PROJECT" -f "$COMPOSE_FILE" down -v >/dev/null 2>&1 || true
}
if [[ "${1:-}" == "--stop" ]]; then
  cleanup
  echo "GreenMail demo stopped."
  exit 0
fi

export CLINIC_MAIL_IMAP_PASSWORD="citas-secret"
export CLINIC_MAIL_SMTP_PASSWORD="citas-secret"

docker compose -p "$PROJECT" -f "$COMPOSE_FILE" up -d
echo "Waiting for GreenMail readiness..."
for _ in $(seq 1 60); do
  if curl -fsS http://127.0.0.1:23080/api/service/readiness >/dev/null 2>&1; then
    break
  fi
  sleep 1
done
curl -fsS http://127.0.0.1:23080/api/service/readiness >/dev/null

uv run clinic-mail mail accounts add \
  --id imap-local --kind imap --host 127.0.0.1 \
  --imap-port 23993 --smtp-port 23465 --security ssl --no-verify-certs \
  --user citas

uv run python - <<'PY'
import ssl
import smtplib
from pathlib import Path

context = ssl._create_unverified_context()  # local GreenMail self-signed certificate
for name in ("A01", "A05", "H01"):
    raw = (Path("corpus") / "eml" / f"{name}.eml").read_bytes()
    with smtplib.SMTP_SSL("127.0.0.1", 23465, context=context, timeout=30) as client:
        client.login("citas", "citas-secret")
        client.sendmail("citas@ceibo-dental.example", ["citas@ceibo-dental.example"], raw)
print("sent A01, A05 and H01 to citas@ceibo-dental.example")
PY

uv run clinic-mail process --account imap-local --model fake
echo "Replies are readable over IMAPS (127.0.0.1:23993) as paciente1@paciente.example."
echo "Run '$0 --stop' to remove the demo containers."
