"""Guards for the consolidated environment configuration surface.

Two rules are enforced here:

1. Every key in an env template is a setting the app (or a known infrastructure
   script) actually reads, so a dead knob like a stale `MOCK_LLM=false` cannot
   silently pretend to work.
2. The app resolves exactly one `.env` file, and a packaged install resolves none,
   so a stray `.env` in the launch directory can never reconfigure it.
"""

from __future__ import annotations

from pathlib import Path

import designdojo.config as config_mod
import pytest
from designdojo.config import Settings

REPO_ROOT = Path(__file__).resolve().parents[2]

# Keys consumed by compose, backup scripts, or the ingress proxy rather than the app.
INFRA_ONLY_KEYS = {
    "ACME_EMAIL_DIRECTIVE",
    "BACKUP_DIR",
    "CLOUDFLARE_TUNNEL_TOKEN",
    "DESIGNDOJO_IMAGE",
    "DESIGNDOJO_UPSTREAM",
    "KEYCLOAK_UPSTREAM",
    "NEXTTURN_BACKEND_UPSTREAM",
    "PRIMARY_DOMAIN",
    "RETENTION_DAYS",
}


def _template_files() -> list[Path]:
    """Returns every tracked env template in the repository."""
    return sorted(
        set(REPO_ROOT.glob(".env*.example"))
        | set(REPO_ROOT.glob("infrastructure/**/.env*.example"))
    )


def _keys(path: Path) -> set[str]:
    """Parses `KEY=value` lines, ignoring comments and blank lines."""
    keys: set[str] = set()
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        keys.add(stripped.split("=", 1)[0].strip().upper())
    return keys


def _documented_names() -> set[str]:
    """Every env name the settings model can read, including aliases."""
    names: set[str] = set()
    for field_name, field in Settings.model_fields.items():
        names.add(field_name.upper())
        choices = getattr(field.validation_alias, "choices", None)
        if choices:
            names.update(str(choice).upper() for choice in choices)
    return names


def test_templates_exist() -> None:
    """The consolidated templates are present and no duplicate app template remains."""
    assert (REPO_ROOT / ".env.example").is_file()
    assert (REPO_ROOT / "infrastructure" / "deploy" / ".env.cloud.example").is_file()
    assert (REPO_ROOT / "infrastructure" / "ingress" / ".env.example").is_file()
    assert not (REPO_ROOT / "backend" / ".env.example").exists()
    assert not (REPO_ROOT / "frontend" / ".env.example").exists()


def test_every_template_key_is_read_by_something() -> None:
    """No template may document a key that neither the app nor infra reads."""
    allowed = _documented_names() | INFRA_ONLY_KEYS
    unknown: dict[str, list[str]] = {}
    for template in _template_files():
        stale = sorted(_keys(template) - allowed)
        if stale:
            unknown[template.relative_to(REPO_ROOT).as_posix()] = stale

    assert not unknown, f"env templates document keys nothing reads: {unknown}"


def test_cloud_template_keeps_the_mode_switch() -> None:
    """A cloud template that cannot flip the deployment mode is unusable."""
    cloud = REPO_ROOT / "infrastructure" / "deploy" / ".env.cloud.example"
    keys = _keys(cloud)
    assert "DEPLOYMENT_MODE" in keys
    assert "CORS_ORIGINS" in keys


def test_documented_names_cover_the_provider_keys() -> None:
    """Provider credentials stay discoverable from the root template."""
    root_keys = _keys(REPO_ROOT / ".env.example")
    for name in ("LLM_PROVIDER", "OPENAI_API_KEY", "OPENAI_BASE_URL", "OPENAI_MODEL"):
        assert name in root_keys


def test_env_resolution_prefers_explicit_override(monkeypatch: pytest.MonkeyPatch) -> None:
    """`DESIGNDOJO_ENV_FILE` wins over everything else."""
    monkeypatch.setenv("DESIGNDOJO_ENV_FILE", "/tmp/deploy.env")
    assert config_mod._resolve_env_files() == (Path("/tmp/deploy.env"),)


def test_env_resolution_uses_repo_env_in_a_checkout(monkeypatch: pytest.MonkeyPatch) -> None:
    """A source checkout resolves to its single root `.env`."""
    monkeypatch.delenv("DESIGNDOJO_ENV_FILE", raising=False)
    assert config_mod._resolve_env_files() == (REPO_ROOT / ".env",)


def test_env_resolution_ignores_launch_directory_when_packaged(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A packaged install reads no `.env`, even one sitting in the current directory."""
    monkeypatch.delenv("DESIGNDOJO_ENV_FILE", raising=False)
    monkeypatch.setattr(config_mod, "REPO_ROOT", tmp_path)
    monkeypatch.chdir(tmp_path)
    (tmp_path / ".env").write_text("LLM_PROVIDER=mock\n", encoding="utf-8")

    assert config_mod._resolve_env_files() == ()
