from __future__ import annotations

import pytest

pytest.importorskip("pydantic_settings")

from app.core.config import Settings


def test_settings_parse_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("KS_ENVIRONMENT", "Production")
    monkeypatch.setenv("KS_CORS_ORIGINS", "https://a.example, https://b.example")
    monkeypatch.setenv("KS_GEMINI_API_KEY", "secret-value")
    settings = Settings(_env_file=None)
    assert settings.is_production
    assert settings.cors_origin_list == ["https://a.example", "https://b.example"]
    assert settings.integrations()["gemini"] is True
    assert "secret-value" not in repr(settings)
