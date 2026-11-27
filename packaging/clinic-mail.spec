# PyInstaller onedir specification for clinic-mail (T22, S68; D14).
#
# Build from the repository root after `uv sync --extra openai --group packaging`
# and `pnpm -C ui build`:
#
#   uv run pyinstaller packaging/clinic-mail.spec --noconfirm
#
# The resulting bundle is dist/clinic-mail/ with the executable and _internal/.

import importlib.util
from pathlib import Path

import sqlite_vec

from PyInstaller.utils.hooks import (
    collect_data_files,
    collect_dynamic_libs,
    collect_submodules,
    copy_metadata,
)

SPEC_DIR = Path(SPECPATH).resolve()
REPO = SPEC_DIR.parent

def _module_available(name: str) -> bool:
    """``find_spec`` raises when a parent package is missing (optional extras)."""
    try:
        return importlib.util.find_spec(name) is not None
    except ModuleNotFoundError:
        return False


hiddenimports = (
    collect_submodules("uvicorn")
    + collect_submodules("langgraph")
    + collect_submodules("langchain_ollama")
    + [
        "langgraph.checkpoint.sqlite",
        "langgraph.checkpoint.sqlite.aio",
        "aiosqlite",
        "sqlite_vec",
        "argon2",
        "_argon2_cffi_bindings",
        "keyring.backends",
        "clinic_email_agent.adapters.persistence.migrations.env",
        "clinic_email_agent.adapters.persistence.migrations.versions",
    ]
)
if _module_available("tiktoken") and _module_available("tiktoken_ext.openai_public"):
    hiddenimports.append("tiktoken_ext.openai_public")
if importlib.util.find_spec("langchain_openai") is not None:
    hiddenimports.extend(collect_submodules("langchain_openai"))
    hiddenimports.extend(collect_submodules("tiktoken_ext"))

datas = (
    collect_data_files("sqlite_vec")
    + collect_data_files("clinic_email_agent")
    + copy_metadata("langgraph")
    + copy_metadata("langchain-core")
    + copy_metadata("langchain-ollama")
    + copy_metadata("pydantic")
    + copy_metadata("agente-correo-clinica")
)
for optional_distribution in ("langchain-openai", "openai"):
    try:
        datas += copy_metadata(optional_distribution)
    except Exception:  # noqa: BLE001 - the openai extra is optional
        pass

# An editable install does not expose these directories under the package, so
# the bundle needs them explicitly (D14). Without them the simulator scenarios,
# `corpus verify` and `eval` fail inside the frozen app.
# Alembic loads env.py and the revision scripts by file path, so they must be
# real files in the bundle, not only modules inside the PYZ archive.
_MIGRATIONS_DIR = REPO / "src/clinic_email_agent/adapters/persistence/migrations"
datas += [
    (str(_MIGRATIONS_DIR / "env.py"), "clinic_email_agent/adapters/persistence/migrations"),
    (
        str(_MIGRATIONS_DIR / "script.py.mako"),
        "clinic_email_agent/adapters/persistence/migrations",
    ),
    (
        str(_MIGRATIONS_DIR / "versions" / "0001_initial.py"),
        "clinic_email_agent/adapters/persistence/migrations/versions",
    ),
    (str(REPO / "corpus" / "eml"), "clinic_email_agent/sample_data/corpus/eml"),
    (str(REPO / "corpus" / "labels.yaml"), "clinic_email_agent/sample_data/corpus"),
    (str(REPO / "corpus" / "MANIFEST.sha256"), "clinic_email_agent/sample_data/corpus"),
    (str(REPO / "evals"), "clinic_email_agent/sample_data/evals"),
]

binaries = collect_dynamic_libs("sqlite_vec")
# ``collect_dynamic_libs`` only understands lib*.so/*.dll/*.dylib, so the
# sqlite-vec extension (vec0.so / vec0.dll / vec0.dylib) is copied explicitly.
# `loadable_path()` resolves next to ``sqlite_vec/__init__.py`` at runtime.
_VEC_DIR = Path(sqlite_vec.__file__).resolve().parent
for _vec_file in sorted(_VEC_DIR.iterdir()):
    if _vec_file.is_file() and _vec_file.suffix in {".py", ".so", ".dll", ".dylib"}:
        datas.append((str(_vec_file), "sqlite_vec"))

a = Analysis(
    [str(SPEC_DIR / "entry.py")],
    pathex=[str(REPO / "src")],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter", "pytest", "hypothesis", "IPython", "matplotlib"],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="clinic-mail",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=True,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="clinic-mail",
)
