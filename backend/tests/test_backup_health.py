import hashlib
import os
from pathlib import Path
import subprocess

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "check_backup_health.sh"


def _write_backup(directory: Path) -> Path:
    backup = directory / "investai-20261227T000000Z.dump"
    backup.write_bytes(b"isolated backup fixture")
    digest = hashlib.sha256(backup.read_bytes()).hexdigest()
    backup.with_name(backup.name + ".sha256").write_text(
        f"{digest}  {backup.name}\n", encoding="utf-8"
    )
    return backup


def _run_check(directory: Path, **overrides: str) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env.update({"BACKUP_DIR": str(directory), "BACKUP_MAX_AGE_MINUTES": "30"})
    env.update(overrides)
    return subprocess.run(
        ["sh", str(SCRIPT)],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )


def test_backup_health_accepts_recent_backup_with_valid_checksum(tmp_path: Path) -> None:
    _write_backup(tmp_path)

    result = _run_check(tmp_path)

    assert result.returncode == 0
    assert "checksum válido" in result.stdout


def test_backup_health_rejects_missing_backup(tmp_path: Path) -> None:
    result = _run_check(tmp_path)

    assert result.returncode != 0
    assert "Nenhum backup" in result.stderr


def test_backup_health_rejects_stale_backup(tmp_path: Path) -> None:
    import time

    backup = _write_backup(tmp_path)
    old_time = time.time() - 3600
    os.utime(backup, (old_time, old_time))

    result = _run_check(tmp_path)

    assert result.returncode != 0
    assert "fora da janela" in result.stderr


def test_backup_health_rejects_invalid_checksum(tmp_path: Path) -> None:
    backup = _write_backup(tmp_path)
    backup.write_bytes(b"tampered backup fixture")

    result = _run_check(tmp_path)

    assert result.returncode != 0
    assert "Checksum" in result.stderr


def test_backup_health_rejects_invalid_age_configuration(tmp_path: Path) -> None:
    _write_backup(tmp_path)

    result = _run_check(tmp_path, BACKUP_MAX_AGE_MINUTES="0")

    assert result.returncode == 2
    assert "inteiro positivo" in result.stderr


def test_backup_health_rejects_unreasonably_large_age_configuration(tmp_path: Path) -> None:
    _write_backup(tmp_path)

    result = _run_check(tmp_path, BACKUP_MAX_AGE_MINUTES="999999999999")

    assert result.returncode == 2
    assert "não pode exceder" in result.stderr
