import json
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).parents[3]
GUARD = REPO_ROOT / "ci" / "verify-pip-audit.py"


def test_guard_accepts_report_with_required_dependency(tmp_path: Path) -> None:
    report = tmp_path / "pip-audit.json"
    report.write_text(
        json.dumps(
            {
                "dependencies": [
                    {"name": "cryptography", "version": "50.0.3", "vulns": []},
                ],
                "fixes": [],
            }
        )
    )

    result = subprocess.run(
        [sys.executable, str(GUARD), str(report), "cryptography"],
        check=False,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, result.stderr


def test_guard_rejects_report_without_required_dependency(tmp_path: Path) -> None:
    report = tmp_path / "pip-audit.json"
    report.write_text(
        json.dumps(
            {
                "dependencies": [
                    {"name": "fastapi", "version": "0.139.2", "vulns": []},
                ],
                "fixes": [],
            }
        )
    )

    result = subprocess.run(
        [sys.executable, str(GUARD), str(report), "cryptography"],
        check=False,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 1
    assert "cryptography" in result.stderr
