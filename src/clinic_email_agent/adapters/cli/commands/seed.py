"""``clinic-mail seed``: idempotent synthetic data and demo users (T8)."""

from __future__ import annotations

import os
from pathlib import Path

import typer
from argon2 import PasswordHasher

from clinic_email_agent.adapters.persistence.db import (
    open_engine,
    run_migrations,
    session_factory,
)
from clinic_email_agent.adapters.persistence.repositories import (
    SqlAppointmentRepo,
    SqlPatientRepo,
    SqlSeedStore,
    SqlUserRepo,
)
from clinic_email_agent.application.services.seeding import SeedReport
from clinic_email_agent.application.services.seeding import seed as seed_service

_ARGON2 = PasswordHasher(time_cost=3, memory_cost=65536, parallelism=4)


def clinic_home() -> Path:
    """Resolve ``CLINIC_HOME`` or the platform user data directory (D38)."""
    configured = os.environ.get("CLINIC_HOME")
    if configured:
        return Path(configured)
    from platformdirs import user_data_dir  # noqa: PLC0415 - only needed without env

    return Path(user_data_dir("agente-correo-clinica"))


def _argon2_hash(password: str) -> str:
    return _ARGON2.hash(password)


def _reset_store(home: Path) -> None:
    db_path = home / "clinic.sqlite"
    for suffix in ("", "-wal", "-shm"):
        candidate = Path(str(db_path) + suffix)
        candidate.unlink(missing_ok=True)


def _print_report(report: SeedReport) -> None:
    prefix = "already seeded" if report.already_seeded else "Seeded"
    typer.echo(
        f"{prefix}: {report.patients} patients, {report.appointments} appointments, "
        f"{report.clinical_records} clinical records, {report.branches} branches, "
        f"{report.practitioners} practitioners, {report.services} services, "
        f"{report.holidays} holidays, {report.users} users"
    )
    if report.indexed_chunks:
        typer.echo(f"Indexed knowledge chunks: {report.indexed_chunks}")
    if report.demo_passwords:
        typer.echo("Demo users created (passwords are printed only once):")
        for username in ("recepcion", "clinician", "admin"):
            password = report.demo_passwords.get(username)
            if password is not None:
                typer.echo(f"  {username}: {password}")


def seed_command(
    demo_users: bool = typer.Option(
        False, "--demo-users", help="Create the recepcion, clinician and admin users."
    ),
    password_env: str | None = typer.Option(
        None,
        "--password-env",
        metavar="VAR",
        help="Read one password for all demo users from this environment variable.",
    ),
    reset: bool = typer.Option(
        False, "--reset", help="Delete and recreate the local business database first."
    ),
    yes: bool = typer.Option(False, "--yes", help="Confirm --reset without prompting."),
) -> None:
    """Seed the synthetic clinic store (idempotent) and optional demo users."""
    home = clinic_home()
    if reset:
        if not yes:
            confirmed = typer.confirm("Delete the local clinic database and reseed it?")
            if not confirmed:
                raise typer.Abort
        _reset_store(home)
    home.mkdir(parents=True, exist_ok=True)
    engine = open_engine(home / "clinic.sqlite")
    try:
        run_migrations(engine)
        sessions = session_factory(engine)
        report = seed_service(
            store=SqlSeedStore(sessions),
            patients=SqlPatientRepo(sessions),
            appointments=SqlAppointmentRepo(sessions),
            users=SqlUserRepo(sessions),
            password_hasher=_argon2_hash,
            demo_users=demo_users,
            password_env=password_env,
        )
    finally:
        engine.dispose()
    _print_report(report)


__all__ = ["clinic_home", "seed_command"]
