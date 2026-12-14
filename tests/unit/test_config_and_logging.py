"""Unit tests for layered configuration precedence and secret-redacting logging."""

from __future__ import annotations

from pathlib import Path

from story_studio.core.config import apply_prompt_creative_overrides, load_effective_config
from story_studio.core.logging import get_logger, redact_secrets


def test_config_precedence_and_env_interpolation(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("LOCAL_MODEL_BASE_URL", "http://localhost:9999/v1")

    user_cfg = tmp_path / "user.yaml"
    user_cfg.write_text("language: en\nquality_mode: fast\n", encoding="utf-8")

    explicit_cfg = tmp_path / "explicit.yaml"
    explicit_cfg.write_text("quality_mode: thorough\n", encoding="utf-8")

    effective = load_effective_config(
        user_config_path=user_cfg,
        explicit_config_path=explicit_cfg,
        project_config={"language": "id", "genre": "scifi"},
        job_config={"genre": "mystery"},
        cli_overrides={"output": {"target_words": 2500}},
    )

    assert effective["language"] == "id"  # project overrides user
    assert effective["quality_mode"] == "thorough"  # explicit overrides user
    assert effective["genre"] == "mystery"  # job overrides project
    assert effective["output"]["target_words"] == 2500  # cli overrides default
    assert effective["models"]["providers"]["local"]["base_url"] == "http://localhost:9999/v1"


def test_prompt_creative_overrides_cannot_alter_budget_or_security() -> None:
    base = {"language": "id", "budget": {"hard_limit": 5000}, "security": {"strict": True}}
    updated = apply_prompt_creative_overrides(
        base,
        {
            "language": "en",
            "genre": "noir",
            "budget": {"hard_limit": 999999999},
            "security": {"strict": False},
        },
    )
    assert updated["language"] == "en"
    assert updated["genre"] == "noir"
    assert updated["budget"]["hard_limit"] == 5000
    assert updated["security"]["strict"] is True


def test_secret_redaction_in_logs(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("CLOUD_PROVIDER_API_KEY", "super-secret-cloud-value-12345")
    text = "Authorization: Bearer tok_abc123456789 sk-live1234567890abcdef key=super-secret-cloud-value-12345"
    redacted = redact_secrets(text)
    assert "tok_abc123456789" not in redacted
    assert "sk-live1234567890abcdef" not in redacted
    assert "super-secret-cloud-value-12345" not in redacted
    assert "[REDACTED]" in redacted

    log_file = tmp_path / "app.log"
    logger = get_logger("test_redaction", log_file=log_file)
    logger.info("Connecting with Bearer secret_token_987654321")
    content = log_file.read_text(encoding="utf-8")
    assert "secret_token_987654321" not in content
    assert "[REDACTED]" in content
