from __future__ import annotations

from pathlib import Path

from app.config import settings
from ingest.diagnostics import CheckResult, _mask_host, run_diagnostics


def test_mask_host_hides_project_prefix() -> None:
    assert _mask_host("aws-0-ap-south-1.pooler.supabase.com") == "***supabase.com"
    assert _mask_host("localhost") == "localhost"
    assert _mask_host(None) == "<none>"


def test_check_result_formatting() -> None:
    assert (
        CheckResult(True, "Settings loaded").format_line() == "[PASS] Settings loaded"
    )
    assert (
        CheckResult(False, "Settings loaded", "missing: database_url").format_line()
        == "[FAIL] Settings loaded (missing: database_url)"
    )


def test_run_diagnostics_reports_missing_credentials_cleanly(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(settings, "gemini_api_key", None)
    monkeypatch.setattr(settings, "database_url", None)

    results = run_diagnostics(verify_gemini_api=False)
    labels = {r.label: r for r in results}
    assert labels["backend/.env file present"].passed is False
    assert labels["Settings loaded"].passed is True
    assert labels["Gemini API key configured"].passed is False
    assert labels["Generation model configured"].passed is True
    assert labels["Embedding model configured"].passed is True
    assert labels["Embedding dimensions = 1536"].passed is True
    assert labels["Database URL configured"].passed is False
