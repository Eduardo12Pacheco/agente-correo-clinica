"""Generate ``docs/THIRD_PARTY.md`` from committed licence snapshots (T22, S74).

The generator is deliberately deterministic: it never shells out during normal
rendering or ``--check``. ``--refresh-python`` recomputes the runtime dependency
closure from the installed environment and ``--refresh-ui`` rewrites the pnpm
licence snapshot; both are explicit maintenance modes. Checksums cover every
bundled ``sample_data`` file and every committed corpus file.
"""

from __future__ import annotations

import hashlib
import importlib.metadata
import json
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any

UI_SNAPSHOT = "ui-licenses.json"
PYTHON_SNAPSHOT = "python-licenses.json"
UI_SCHEMA = "clinic-mail.ui-licenses/v1"
PYTHON_SCHEMA = "clinic-mail.python-licenses/v1"
CHECKSUMS_BEGIN = "<!-- BEGIN CHECKSUMS -->"
CHECKSUMS_END = "<!-- END CHECKSUMS -->"

_OPENAI_EXTRA = "openai"
_PROJECT_DISTRIBUTION = "agente-correo-clinica"

_LICENSE_ALIASES = {
    "mit license": "MIT",
    "mit": "MIT",
    "bsd license": "BSD-3-Clause",
    "bsd-3-clause": "BSD-3-Clause",
    "apache software license": "Apache-2.0",
    "apache license, version 2.0": "Apache-2.0",
    "apache-2.0": "Apache-2.0",
    "mpl-2.0": "MPL-2.0",
    "isc": "ISC",
    "mpl 2.0": "MPL-2.0",
}


@dataclass(frozen=True)
class StaticComponent:
    name: str
    version: str
    license: str
    url: str


STATIC_COMPONENTS: tuple[StaticComponent, ...] = (
    StaticComponent(
        "qwen2.5:7b-instruct",
        "7b-instruct",
        "Apache-2.0",
        "https://ollama.com/library/qwen2.5",
    ),
    StaticComponent("bge-m3", "latest", "MIT", "https://ollama.com/library/bge-m3"),
    StaticComponent(
        "GreenMail",
        "2.1.15",
        "Apache-2.0",
        "https://greenmail-mail-test.github.io/greenmail/",
    ),
    StaticComponent("Ollama", "0.40.17", "MIT", "https://github.com/ollama/ollama"),
    StaticComponent("uv", "0.13.9", "MIT OR Apache-2.0", "https://github.com/astral-sh/uv"),
    StaticComponent("Hatchling", "1.27", "MIT", "https://github.com/pypa/hatch"),
    StaticComponent("pnpm", "12.21.0", "MIT", "https://pnpm.io/"),
    StaticComponent(
        "PyInstaller",
        "6.22.3",
        "GPL-2.0-or-later with bootloader exception",
        "https://pyinstaller.org/",
    ),
    StaticComponent(
        "pyinstaller-hooks-contrib",
        "2026.10",
        "Apache-2.0",
        "https://github.com/pyinstaller/pyinstaller-hooks-contrib",
    ),
    StaticComponent("Playwright", "1.65.1", "Apache-2.0", "https://playwright.dev/"),
    StaticComponent("axe-core", "4.14.0", "MPL-2.0", "https://github.com/dequelabs/axe-core"),
    StaticComponent("Hypothesis", "6.170.17", "MPL-2.0", "https://hypothesis.readthedocs.io/"),
    StaticComponent("reportlab", "5.1.0", "BSD-3-Clause", "https://www.reportlab.com/"),
    StaticComponent("Faker", "40.63.0", "MIT", "https://faker.readthedocs.io/"),
    StaticComponent("actionlint", "latest", "MIT", "https://github.com/rhysd/actionlint"),
    StaticComponent("shellcheck", "latest", "GPL-3.0", "https://www.shellcheck.net/"),
    StaticComponent("Inter", "5.3.0", "OFL-1.1", "https://github.com/rsms/inter"),
    StaticComponent(
        "JetBrains Mono",
        "5.3.0",
        "OFL-1.1",
        "https://www.jetbrains.com/lp/mono/",
    ),
)


def _snapshot_path(repo: Path, name: str) -> Path:
    return repo / "docs" / "assets" / name


def _load_snapshot(repo: Path, name: str) -> dict[str, Any]:
    path = _snapshot_path(repo, name)
    if not path.is_file():
        raise FileNotFoundError(f"missing licence snapshot: {path}")
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict) or "packages" not in payload:
        raise ValueError(f"invalid licence snapshot: {path}")
    return payload


def _normalise_license(value: str) -> str:
    cleaned = " ".join(value.split()).strip().rstrip(".")
    return _LICENSE_ALIASES.get(cleaned.lower(), cleaned or "unspecified")


def _license_from_metadata(metadata: importlib.metadata.PackageMetadata) -> str:
    expression = metadata.get("License-Expression")
    if expression:
        return _normalise_license(expression)
    for classifier in metadata.get_all("Classifier") or []:
        if classifier.startswith("License :: OSI Approved ::"):
            return _normalise_license(classifier.rsplit("::", 1)[-1].strip())
    raw = metadata.get("License")
    if raw:
        return _normalise_license(raw)
    return "unspecified"


def _requirement_name(requirement: str) -> str | None:
    try:
        from packaging.requirements import Requirement  # noqa: PLC0415 - optional parser
    except ImportError:  # pragma: no cover - packaging ships with the build toolchain
        head = requirement.split(";", 1)[0].strip()
        head = head.split("[", 1)[0]
        for separator in ("==", ">=", "<=", "~=", ">", "<", "!=", "==="):
            head = head.split(separator, 1)[0]
        return head.strip() or None
    parsed = Requirement(requirement)
    marker = parsed.marker
    if marker is not None:
        environment = {"extra": _OPENAI_EXTRA}
        try:
            if not marker.evaluate(environment):
                return None
        except Exception:  # pragma: no cover - unknown marker variables
            if "extra" in str(marker) and _OPENAI_EXTRA not in str(marker):
                return None
    return parsed.name


def python_license_rows() -> list[dict[str, str]]:
    """Return the runtime dependency closure with versions and licences."""
    try:
        root = importlib.metadata.distribution(_PROJECT_DISTRIBUTION)
    except importlib.metadata.PackageNotFoundError:
        return []
    pending = list(root.requires or [])
    seen: set[str] = set()
    rows: list[dict[str, str]] = []
    while pending:
        requirement = pending.pop()
        name = _requirement_name(requirement)
        if not name:
            continue
        key = name.lower().replace("_", "-")
        if key in seen:
            continue
        seen.add(key)
        try:
            distribution = importlib.metadata.distribution(name)
        except importlib.metadata.PackageNotFoundError:
            continue
        metadata = distribution.metadata
        url = metadata.get("Home-page") or ""
        project_urls = metadata.get_all("Project-URL") or []
        if not url and project_urls:
            url = project_urls[0].split(",", 1)[-1].strip()
        if not url or "TODO" in url.upper():
            # Some upstream metadata ships placeholder home pages (sqlite-vec is
            # one); fall back to the canonical PyPI page instead of publishing it.
            url = f"https://pypi.org/project/{metadata.get('Name') or name}/"
        rows.append(
            {
                "name": metadata.get("Name") or name,
                "version": distribution.version,
                "license": _license_from_metadata(metadata),
                "url": url,
            }
        )
        pending.extend(distribution.requires or [])
    return sorted(rows, key=lambda row: row["name"])


def normalise_ui_snapshot(raw: str) -> str:
    """Normalise ``pnpm licenses list --prod --json`` into a path-free snapshot."""
    payload = json.loads(raw)
    packages: list[dict[str, Any]] = []
    for license_name, entries in payload.items():
        for entry in entries:
            packages.append(
                {
                    "name": entry["name"],
                    "versions": sorted(str(version) for version in entry.get("versions", [])),
                    "license": _normalise_license(str(entry.get("license") or license_name)),
                }
            )
    packages.sort(key=lambda package: (package["name"].lower(), package["license"]))
    return (
        json.dumps(
            {"schema": UI_SCHEMA, "packages": packages},
            ensure_ascii=False,
            indent=2,
            sort_keys=False,
        )
        + "\n"
    )


def render_python_snapshot(rows: list[dict[str, str]]) -> str:
    packages = sorted(rows, key=lambda row: row["name"])
    return (
        json.dumps(
            {"schema": PYTHON_SCHEMA, "packages": packages},
            ensure_ascii=False,
            indent=2,
        )
        + "\n"
    )


def refresh_ui_snapshot(repo: Path) -> None:
    """Rewrite the UI snapshot from pnpm (requires ``ui/node_modules``)."""
    result = subprocess.run(
        ["pnpm", "-C", "ui", "licenses", "list", "--prod", "--json"],  # noqa: S607
        cwd=repo,
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(f"pnpm licenses failed: {result.stderr.strip()}")
    _snapshot_path(repo, UI_SNAPSHOT).write_text(
        normalise_ui_snapshot(result.stdout), encoding="utf-8"
    )


def refresh_python_snapshot(repo: Path) -> None:
    """Rewrite the Python snapshot from the installed runtime environment."""
    _snapshot_path(repo, PYTHON_SNAPSHOT).write_text(
        render_python_snapshot(python_license_rows()), encoding="utf-8"
    )


def checksum_rows(repo: Path) -> list[dict[str, str]]:
    """Return SHA-256 rows for every bundled data file, sorted by path."""
    rows: list[dict[str, str]] = []
    roots = (
        repo / "src" / "clinic_email_agent" / "sample_data",
        repo / "corpus",
    )
    for root in roots:
        if not root.is_dir():
            continue
        for path in sorted(root.rglob("*")):
            if not path.is_file():
                continue
            if "__pycache__" in path.parts or path.suffix in {".pyc", ".pyo"}:
                continue
            if path.name in {".gitkeep", ".DS_Store"}:
                continue
            relative = path.relative_to(repo).as_posix()
            rows.append(
                {
                    "path": relative,
                    "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                }
            )
    rows.sort(key=lambda row: row["path"])
    return rows


def _table(header: tuple[str, ...], rows: list[tuple[str, ...]]) -> list[str]:
    lines = [
        "| " + " | ".join(header) + " |",
        "|" + "|".join("---" for _ in header) + "|",
    ]
    lines.extend("| " + " | ".join(row) + " |" for row in rows)
    return lines


def render_third_party_doc(repo: Path) -> str:
    """Render the full Spanish third-party notice document."""
    python_rows = _load_snapshot(repo, PYTHON_SNAPSHOT)["packages"]
    ui_rows = _load_snapshot(repo, UI_SNAPSHOT)["packages"]
    checksums = checksum_rows(repo)

    lines = [
        "# Terceros y licencias",
        "",
        "Documento generado por `clinic-mail docs third-party`. No editar a mano.",
        "El proyecto se distribuye con licencia MIT; cada componente conserva su",
        "propia licencia. Las dependencias de ejecución y de la interfaz se",
        "registran a partir de instantáneas versionadas en `docs/assets/`, de modo",
        "que `--check` no necesita `uv` ni `pnpm` y funciona igual en Linux,",
        "Windows y macOS.",
        "",
        "## Componentes de Python",
        "",
        "Dependencias de ejecución incluidas en la rueda y en los binarios, con su",
        "cierre transitivo y la extra opcional `openai`.",
        "",
        *_table(
            ("Componente", "Versión", "Licencia"),
            [(str(row["name"]), str(row["version"]), str(row["license"])) for row in python_rows],
        ),
        "",
        "## Dependencias de la interfaz",
        "",
        "Paquetes de producción de `ui/` (React, Radix, TanStack, Recharts,",
        "Tailwind y las fuentes empaquetadas por `@fontsource`).",
        "",
        *_table(
            ("Componente", "Versión", "Licencia"),
            [
                (
                    str(row["name"]),
                    ", ".join(str(version) for version in row["versions"]),
                    str(row["license"]),
                )
                for row in ui_rows
            ],
        ),
        "",
        "## Modelos y servidores descargados por el usuario",
        "",
        "Nunca se empaquetan en el repositorio ni en la rueda; el usuario los",
        "obtiene con `ollama pull` o Docker.",
        "",
        *_table(
            ("Componente", "Versión", "Licencia", "Origen"),
            [(row.name, row.version, row.license, row.url) for row in STATIC_COMPONENTS[:4]],
        ),
        "",
        "## Herramientas de compilación y pruebas",
        "",
        "No se distribuyen dentro del producto (excepto PyInstaller, que solo",
        "genera el binario). Se listan para completar la trazabilidad de licencias.",
        "",
        *_table(
            ("Herramienta", "Versión", "Licencia", "Origen"),
            [(row.name, row.version, row.license, row.url) for row in STATIC_COMPONENTS[4:]],
        ),
        "",
        "## Datos y resultados",
        "",
        "Los datos de la clínica son sintéticos y ficticios.",
        "",
        "### Informe de evaluación",
        "",
        "El informe (`docs/EVAL.md`) se genera con `clinic-mail docs eval` y no",
        "incluye datos personales reales. Los PDFs de la base de conocimiento se",
        "generan con `reportlab` a partir de los Markdown del repositorio.",
        "",
        "## Archivos empaquetados y sus SHA-256",
        "",
        "La tabla siguiente cubre todos los archivos de",
        "`src/clinic_email_agent/sample_data/` y `corpus/`; cualquier cambio en",
        "esos datos exige regenerar este documento.",
        "",
        CHECKSUMS_BEGIN,
        "",
        *_table(
            ("Archivo", "SHA-256"),
            [(row["path"], row["sha256"]) for row in checksums],
        ),
        "",
        CHECKSUMS_END,
        "",
        "## Cómo regenerar",
        "",
        "```bash",
        "uv run clinic-mail docs third-party --refresh-python",
        "pnpm -C ui install --frozen-lockfile",
        "uv run clinic-mail docs third-party --refresh-ui",
        "uv run clinic-mail docs third-party",
        "uv run clinic-mail docs third-party --check",
        "```",
        "",
    ]
    return "\n".join(lines)


__all__ = [
    "CHECKSUMS_BEGIN",
    "CHECKSUMS_END",
    "PYTHON_SCHEMA",
    "PYTHON_SNAPSHOT",
    "STATIC_COMPONENTS",
    "UI_SCHEMA",
    "UI_SNAPSHOT",
    "checksum_rows",
    "normalise_ui_snapshot",
    "python_license_rows",
    "refresh_python_snapshot",
    "refresh_ui_snapshot",
    "render_python_snapshot",
    "render_third_party_doc",
]
