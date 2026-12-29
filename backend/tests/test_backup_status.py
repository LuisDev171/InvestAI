import os
from pathlib import Path
import subprocess

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "write_backup_status.sh"


def _write_status(directory: Path, result: str) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env.update({"BACKUP_DIR": str(directory), "BACKUP_METRICS_DIR": str(directory / "metrics")})
    return subprocess.run(
        ["sh", str(SCRIPT), result],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )


def _metrics(directory: Path) -> dict[str, float]:
    path = directory / "metrics" / "investai_backup.prom"
    values: dict[str, float] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if line and not line.startswith("#"):
            name, value = line.split()
            values[name] = float(value)
    return values


def test_successful_backup_status_sets_last_success_and_attempt(tmp_path: Path) -> None:
    result = _write_status(tmp_path, "success")

    assert result.returncode == 0
    metrics = _metrics(tmp_path)
    assert metrics["investai_backup_last_success_timestamp_seconds"] > 0
    assert metrics["investai_backup_last_attempt_timestamp_seconds"] > 0
    assert metrics["investai_backup_last_attempt_success"] == 1


def test_failed_attempt_preserves_last_success_and_sets_failure(tmp_path: Path) -> None:
    assert _write_status(tmp_path, "success").returncode == 0
    previous = _metrics(tmp_path)["investai_backup_last_success_timestamp_seconds"]

    result = _write_status(tmp_path, "failure")

    assert result.returncode == 0
    metrics = _metrics(tmp_path)
    assert metrics["investai_backup_last_success_timestamp_seconds"] == previous
    assert metrics["investai_backup_last_attempt_success"] == 0
    assert metrics["investai_backup_last_attempt_timestamp_seconds"] >= previous


def test_first_failed_attempt_reports_no_success(tmp_path: Path) -> None:
    result = _write_status(tmp_path, "failure")

    assert result.returncode == 0
    metrics = _metrics(tmp_path)
    assert metrics["investai_backup_last_success_timestamp_seconds"] == 0
    assert metrics["investai_backup_last_attempt_success"] == 0


def test_status_writer_rejects_unknown_result(tmp_path: Path) -> None:
    result = _write_status(tmp_path, "unknown")

    assert result.returncode == 2
    assert not (tmp_path / "metrics" / "investai_backup.prom").exists()
