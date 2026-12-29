"""Tests for the limit on mutants that survive."""

import json
from pathlib import Path

import mutation
import pytest


@pytest.mark.parametrize(("minimum", "code"), [(90, 0), (90.1, 1)])
def test_limit(
    minimum: float,
    code: int,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Mutants that never finish are caught, and those without a test are not."""
    counts = {"killed": 8, "timeout": 1, "survived": 0, "suspicious": 0, "no_tests": 1}
    path = tmp_path / "statistics.json"
    path.write_text(json.dumps(counts), encoding="utf-8")
    monkeypatch.setattr(mutation, "STATISTICS", path)
    assert mutation.main(minimum) == code
    assert "caught 9 of 10 mutants, 90.0%" in capsys.readouterr().out
