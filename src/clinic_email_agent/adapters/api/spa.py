"""SPA static mount with a clear fallback when the UI was never built (T16/T17)."""

from __future__ import annotations

from importlib import resources
from pathlib import Path

from fastapi import FastAPI, Request, status
from fastapi.responses import FileResponse, HTMLResponse, Response
from fastapi.staticfiles import StaticFiles

from clinic_email_agent.adapters.api.deps import problem

_FALLBACK = """<!doctype html>
<html lang="es-EC">
<head><meta charset="utf-8"><title>clinic-mail</title></head>
<body style="font-family: system-ui, sans-serif; margin: 4rem auto; max-width: 44rem;">
  <h1>UI not built</h1>
  <p>This source checkout does not include the compiled web console yet.</p>
  <p>Run <code>clinic-mail ui build</code> (requires pnpm and Node 22+), then reload.</p>
  <p>The REST API is available under <code>/api/v1</code>.</p>
</body>
</html>
"""


def static_dir() -> Path | None:
    """Return the built UI directory when it exists in this installation."""
    try:
        candidate = Path(str(resources.files("clinic_email_agent").joinpath("web", "static")))
    except (ModuleNotFoundError, FileNotFoundError):
        return None
    return candidate if (candidate / "index.html").is_file() else None


def mount_spa(app: FastAPI) -> None:
    """Mount the built SPA or register the source-checkout fallback route."""
    directory = static_dir()
    if directory is None:

        @app.get("/{path:path}", include_in_schema=False)
        def fallback(path: str) -> HTMLResponse:
            if path.startswith("api/"):
                raise problem(
                    status.HTTP_404_NOT_FOUND,
                    title="Not found",
                    code="not_found",
                    detail=f"/{path}",
                )
            return HTMLResponse(_FALLBACK)

        return

    assets = directory / "assets"
    if assets.is_dir():
        app.mount("/assets", StaticFiles(directory=assets), name="assets")

    @app.get("/{path:path}", include_in_schema=False, response_model=None)
    def spa(path: str, request: Request) -> Response:
        del request
        if path.startswith("api/"):
            raise problem(
                status.HTTP_404_NOT_FOUND,
                title="Not found",
                code="not_found",
                detail=f"/{path}",
            )
        candidate = (directory / path).resolve()
        if path and candidate.is_file() and directory.resolve() in candidate.parents:
            return FileResponse(candidate)
        return FileResponse(directory / "index.html")


__all__ = ["mount_spa", "static_dir"]
