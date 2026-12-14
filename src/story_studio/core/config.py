"""Layered configuration loader with precedence and env interpolation."""

from __future__ import annotations

import copy
import os
import re
from pathlib import Path
from typing import Any

import yaml

_ENV_VAR_RE = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}")

# Keys that prompt instructions may never override
PROTECTED_ROOT_KEYS = {"security", "privacy", "copyright"}


def deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    """Recursively merge override dict into a copy of base."""
    result = copy.deepcopy(base)
    for key, val in override.items():
        if isinstance(val, dict) and isinstance(result.get(key), dict):
            result[key] = deep_merge(result[key], val)
        elif val is not None:
            result[key] = copy.deepcopy(val)
    return result


def interpolate_env(value: Any) -> Any:
    """Resolve ${VAR} placeholders from environment variables without storing secrets."""
    if isinstance(value, str):
        return _ENV_VAR_RE.sub(lambda m: os.environ.get(m.group(1), ""), value)
    if isinstance(value, dict):
        return {k: interpolate_env(v) for k, v in value.items()}
    if isinstance(value, list):
        return [interpolate_env(v) for v in value]
    return value


def load_yaml_file(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    if raw is None:
        return {}
    if not isinstance(raw, dict):
        raise ValueError(f"Configuration file must contain a YAML mapping: {path}")
    return raw


def find_repo_root(start: Path | None = None) -> Path:
    """Locate repository/package root containing config/ or pyproject.toml."""
    current = (start or Path.cwd()).resolve()
    for candidate in [current, *current.parents]:
        if (candidate / "config" / "defaults.yaml").exists() or (candidate / "pyproject.toml").exists():
            return candidate
    return current


def load_effective_config(
    *,
    repo_root: Path | None = None,
    user_config_path: Path | None = None,
    project_config: dict[str, Any] | None = None,
    job_config: dict[str, Any] | None = None,
    cli_overrides: dict[str, Any] | None = None,
    explicit_config_path: Path | None = None,
) -> dict[str, Any]:
    """
    Resolve configuration using 5-layer precedence (lowest -> highest):
    5. System defaults (config/defaults.yaml, config/models.yaml, config/budgets.yaml)
    4. User configuration (~/.config/story-studio/config.yaml or explicit_config_path)
    3. Project configuration (project.yaml)
    2. Job configuration
    1. Explicit CLI/API arguments
    """
    root = find_repo_root(repo_root)
    system_defaults = load_yaml_file(root / "config" / "defaults.yaml")
    models_cfg = load_yaml_file(root / "config" / "models.yaml")
    budgets_cfg = load_yaml_file(root / "config" / "budgets.yaml")
    pricing_cfg = load_yaml_file(root / "config" / "pricing.yaml")

    merged: dict[str, Any] = deep_merge(
        system_defaults,
        {
            "models": models_cfg,
            "budgets": budgets_cfg,
            "pricing": pricing_cfg,
        },
    )

    default_user_cfg = user_config_path or (Path.home() / ".config" / "story-studio" / "config.yaml")
    if default_user_cfg.exists():
        merged = deep_merge(merged, load_yaml_file(default_user_cfg))

    if explicit_config_path is not None:
        merged = deep_merge(merged, load_yaml_file(explicit_config_path))

    if project_config:
        merged = deep_merge(merged, project_config)

    if job_config:
        merged = deep_merge(merged, job_config)

    if cli_overrides:
        merged = deep_merge(merged, cli_overrides)

    return interpolate_env(merged)


def apply_prompt_creative_overrides(
    config: dict[str, Any], prompt_overrides: dict[str, Any]
) -> dict[str, Any]:
    """Allow creative settings from prompt while blocking security/budget overrides."""
    allowed_creative_keys = {"language", "genre", "tone", "pov", "output", "quality_mode"}
    filtered = {k: v for k, v in prompt_overrides.items() if k in allowed_creative_keys}
    return deep_merge(config, filtered)
