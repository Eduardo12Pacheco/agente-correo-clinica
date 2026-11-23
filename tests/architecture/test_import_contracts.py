"""Import-linter contracts are part of the build gate (D1)."""

import shutil
import subprocess
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def test_import_contracts_are_kept() -> None:
    lint_imports = shutil.which("lint-imports")
    assert lint_imports is not None, "lint-imports must be installed in the test environment"

    result = subprocess.run(  # noqa: S603 - fixed executable resolved above, no user input
        [lint_imports],
        cwd=PROJECT_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )

    output = result.stdout + result.stderr
    assert result.returncode == 0, output
    assert "3 kept, 0 broken" in output, output
