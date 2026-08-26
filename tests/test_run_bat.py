from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BAT = ROOT / "run.bat"


def test_run_bat_uses_crlf_and_ascii():
    data = BAT.read_bytes()
    assert data, "run.bat is empty"
    assert b"\r\n" in data
    assert data.count(b"\n") == data.count(b"\r\n"), "run.bat has Unix LF; Windows cmd needs CRLF"
    assert all(b < 128 for b in data), "run.bat must be ASCII so cmd.exe does not misparse UTF-8"


def test_run_bat_starts_app_via_venv():
    text = BAT.read_bytes().decode("ascii")
    assert "main.py" in text
    assert ".venv" in text
    assert "requirements.txt" in text
    assert "py -3" in text
    assert "Scripts\\python.exe" in text
    assert "chcp 65001" not in text
