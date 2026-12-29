import os
import subprocess
import sys
from pathlib import Path

import pytest


RELAY = Path(__file__).resolve().parents[2] / "monitoring" / "alert-webhook-relay.py"


@pytest.mark.parametrize(
    "destination",
    [
        "",
        "http://hooks.example.test/alerts",
        "https://user:secret@hooks.example.test/alerts",
        "https://hooks.example.test/alerts#fragment",
        "https:///missing-host",
    ],
)
def test_alert_relay_rejects_unsafe_or_missing_destination(destination: str) -> None:
    environment = os.environ.copy()
    environment["ALERT_WEBHOOK_URL"] = destination
    result = subprocess.run(
        [sys.executable, str(RELAY)],
        env=environment,
        capture_output=True,
        text=True,
        timeout=5,
        check=False,
    )
    assert result.returncode != 0
    assert "absolute HTTPS URL" in result.stderr
    assert "secret" not in result.stderr
