"""PyInstaller entry point for the clinic-mail onedir bundle (T22, S68)."""

from __future__ import annotations

import multiprocessing


def main() -> None:
    multiprocessing.freeze_support()
    from clinic_email_agent.adapters.cli.main import app  # noqa: PLC0415 - frozen import

    app()


if __name__ == "__main__":
    main()
