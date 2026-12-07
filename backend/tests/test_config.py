from __future__ import annotations

import json
from pathlib import Path

import pytest
from designdojo import config as config_mod
from designdojo.config import Settings, save_user_config
from designdojo.graph.checkpointer import InterviewCheckpointer
from designdojo.graph.moderator import ModeratorNode
from designdojo.llm.client import UniversalLLMClient
from designdojo.loaders.problem_loader import get_problems_dir
from designdojo.models.state import InterviewState
from designdojo.observability.models import Trace
from designdojo.observability.store import LocalTraceStore
from designdojo.schemas.config import ConfigUpdateRequest, TaskModelUpdate
from designdojo.services.config_service import ConfigService


def test_settings_precedence_env_and_dotenv_beat_user_config(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Precedence must be: init > env var > .env > ~/.designdojo/config.json > defaults."""
    user_cfg_path = tmp_path / "user_config.json"
    save_user_config(
        {
            "llm_provider": "anthropic",
            "anthropic_model": "from-user-json",
            "port": 9001,
        },
        path=user_cfg_path,
    )
    monkeypatch.setattr(config_mod, "USER_CONFIG_PATH", user_cfg_path)

    dotenv_path = tmp_path / ".env"
    dotenv_path.write_text("LLM_PROVIDER=openai\nPORT=9002\n", encoding="utf-8")

    # Clear process env vars that would shadow .env
    monkeypatch.delenv("LLM_PROVIDER", raising=False)
    monkeypatch.delenv("PORT", raising=False)
    monkeypatch.delenv("BACKEND_PORT", raising=False)
    monkeypatch.delenv("ANTHROPIC_MODEL", raising=False)

    # 1. .env overrides config.json, while config.json still supplies unset fields
    s_dotenv = Settings(_env_file=dotenv_path)
    assert s_dotenv.llm_provider == "openai"
    assert s_dotenv.port == 9002
    assert s_dotenv.anthropic_model == "from-user-json"

    # 2. Process env overrides .env and config.json
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("PORT", "9003")
    s_env = Settings(_env_file=dotenv_path)
    assert s_env.llm_provider == "gemini"
    assert s_env.port == 9003

    # 3. Explicit init kwargs override everything
    s_init = Settings(_env_file=dotenv_path, llm_provider="mock", port=9004)
    assert s_init.llm_provider == "mock"
    assert s_init.port == 9004


def test_settings_accepts_legacy_backend_host_port_aliases(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """BACKEND_HOST and BACKEND_PORT aliases remain compatible with HOST and PORT."""
    monkeypatch.setattr(config_mod, "USER_CONFIG_PATH", tmp_path / "missing.json")
    monkeypatch.delenv("HOST", raising=False)
    monkeypatch.delenv("PORT", raising=False)
    monkeypatch.setenv("BACKEND_HOST", "127.0.0.1")
    monkeypatch.setenv("BACKEND_PORT", "8123")

    s = Settings(_env_file=None)
    assert s.host == "127.0.0.1"
    assert s.port == 8123


def test_config_service_updates_provider_specific_fields(tmp_path: Path) -> None:
    """Updating anthropic/gemini/ollama models must not overwrite openai_model."""
    cfg_file = tmp_path / "config.json"
    s = Settings(_env_file=None, llm_provider="openai", openai_model="gpt-4o")
    svc = ConfigService(settings=s, config_path=cfg_file)

    # Update Anthropic
    res = svc.update_config(
        ConfigUpdateRequest(
            provider="anthropic",
            api_key="sk-ant-1234567890abcdef",
            model="claude-3-7-sonnet",
            base_url="https://api.anthropic.com/v1",
        )
    )
    assert res.provider == "anthropic"
    assert res.model == "claude-3-7-sonnet"
    assert res.has_key is True
    assert s.anthropic_model == "claude-3-7-sonnet"
    assert s.openai_model == "gpt-4o"

    status = svc.get_config_status()
    assert status.provider == "anthropic"
    assert status.model == "claude-3-7-sonnet"
    assert status.masked_key == "sk-ant-1...cdef"
    assert "anthropic" in status.provider_defaults

    # Update Ollama (local, no API key required)
    res_oll = svc.update_config(
        ConfigUpdateRequest(
            provider="ollama",
            model="llama3.2:latest",
            base_url="http://localhost:11434",
        )
    )
    assert res_oll.provider == "ollama"
    assert res_oll.model == "llama3.2:latest"
    assert res_oll.has_key is True
    assert s.ollama_model == "llama3.2:latest"
    assert s.openai_model == "gpt-4o"

    persisted = json.loads(cfg_file.read_text(encoding="utf-8"))
    assert persisted["anthropic_model"] == "claude-3-7-sonnet"
    assert persisted["ollama_model"] == "llama3.2:latest"


def test_llm_client_reads_centralized_timeout_and_normalizes_ollama_v1(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """UniversalLLMClient uses Settings timeout and ensures Ollama /v1 compatibility."""
    monkeypatch.setattr(config_mod.settings, "llm_timeout_seconds", 12.5)
    monkeypatch.setattr(config_mod.settings, "ollama_host", "http://localhost:11434")
    monkeypatch.setattr(config_mod.settings, "ollama_model", "qwen2.5-coder:14b")

    client = UniversalLLMClient(provider="ollama")
    assert client.timeout == 12.5
    assert client.model == "qwen2.5-coder:14b"
    assert client.base_url == "http://localhost:11434/v1"


def test_moderator_is_pure_code_even_with_live_anthropic_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """ModeratorNode never initializes an LLM router even when Anthropic keys are set."""
    monkeypatch.setattr(config_mod.settings, "llm_provider", "anthropic")
    monkeypatch.setattr(config_mod.settings, "anthropic_api_key", "sk-ant-live-key")

    mod = ModeratorNode()
    assert mod.model_name == "deterministic-code-router"
    assert mod._llm is None


def test_problem_loader_honors_problems_dir_setting(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """get_problems_dir() uses settings.problems_dir when set and fails fast if missing."""
    custom_dir = tmp_path / "custom_problems"
    custom_dir.mkdir()
    monkeypatch.setattr(config_mod.settings, "problems_dir", str(custom_dir))
    assert get_problems_dir() == custom_dir

    monkeypatch.setattr(config_mod.settings, "problems_dir", str(tmp_path / "does_not_exist"))
    with pytest.raises(FileNotFoundError, match="Configured problems_dir not found"):
        get_problems_dir()


def test_storage_retention_uses_centralized_settings(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Checkpointer & TraceStore default retention limits come from Settings."""
    monkeypatch.setattr(config_mod.settings, "checkpoint_keep_last_n", 2)
    chk = InterviewCheckpointer(db_path=str(tmp_path / "ckpts.db"))
    for turn in range(1, 6):
        chk.save_state("sess-1", InterviewState(problem="url-shortener", turnCount=turn))
    pruned = chk.compact_checkpoints("sess-1")
    # Preserves turn 1 + latest 2 (turns 4, 5) => deletes turns 2, 3
    assert pruned == 2
    assert [c["turn_count"] for c in chk.list_checkpoints("sess-1")] == [1, 4, 5]

    monkeypatch.setattr(config_mod.settings, "traces_keep_last_n", 2)
    store = LocalTraceStore(db_path=tmp_path / "traces.db")
    for idx in range(4):
        store.save_trace(
            Trace(
                session_id="sess-1",
                turn_number=idx + 1,
                problem_id="url-shortener",
                stage="CLARIFYING",
                user_message=f"msg {idx}",
            )
        )
    deleted_traces = store.prune_old_traces()
    assert deleted_traces == 2
    assert len(store.list_traces()) == 2


def test_task_model_routing_defaults_overrides_and_key_isolation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Per-task overrides resolve cleanly, accept renderer alias, and never leak keys."""
    from designdojo.llm.client import get_llm_client

    monkeypatch.setattr(config_mod.settings, "llm_provider", "openai")
    monkeypatch.setattr(config_mod.settings, "openai_api_key", "sk-primary-secret-12345678")
    monkeypatch.setattr(config_mod.settings, "openai_base_url", "https://api.openai.com/v1")
    monkeypatch.setattr(config_mod.settings, "openai_model", "gpt-4o-mini")
    monkeypatch.setattr(config_mod.settings, "analyzer_model", "qwen3.5:4B")
    monkeypatch.setattr(config_mod.settings, "interviewer_model", "qwen3-1.7b")
    monkeypatch.setattr(
        config_mod.settings, "analyzer_base_url", "http://192.168.20.166:8080/v1"
    )
    monkeypatch.setattr(config_mod.settings, "analyzer_api_key", "")
    monkeypatch.setattr(config_mod.settings, "interviewer_base_url", "")
    monkeypatch.setattr(config_mod.settings, "interviewer_api_key", "")
    monkeypatch.setattr(config_mod.settings, "analyzer_provider", "")
    monkeypatch.setattr(config_mod.settings, "interviewer_provider", "")

    # Analyzer hits custom local/VPN URL without leaking primary OpenAI key
    analyzer_client = get_llm_client(task="analyzer")
    assert analyzer_client.model == "qwen3.5:4B"
    assert analyzer_client.base_url == "http://192.168.20.166:8080/v1"
    assert analyzer_client.api_key == "local"

    # Interviewer (and `renderer` alias) inherits primary endpoint & key while using fast model
    interviewer_client = get_llm_client(task="interviewer")
    renderer_alias_client = get_llm_client(task="renderer")
    assert interviewer_client.model == "qwen3-1.7b"
    assert renderer_alias_client.model == "qwen3-1.7b"
    assert interviewer_client.base_url == "https://api.openai.com/v1"
    assert interviewer_client.api_key == "sk-primary-secret-12345678"

    # Settings accepts legacy RENDERER_MODEL env alias seamlessly
    monkeypatch.setenv("RENDERER_MODEL", "granite-4.2-3b")
    env_settings = Settings(_env_file=None)
    assert env_settings.interviewer_model == "granite-4.2-3b"

    # ConfigService persists and masks task_models cleanly
    cfg_file = tmp_path / "task_cfg.json"
    svc = ConfigService(
        settings=Settings(_env_file=None, llm_provider="openai"), config_path=cfg_file
    )
    res = svc.update_config(
        ConfigUpdateRequest(
            task_models={
                "analyzer": TaskModelUpdate(
                    model="gemma-4-26b",
                    base_url="https://openrouter.ai/api/v1",
                    api_key="sk-or-task-99998888",
                ),
                "interviewer": TaskModelUpdate(model="qwen3-1.7b"),
            }
        )
    )
    assert res.task_models["analyzer"].model == "gemma-4-26b"
    assert res.task_models["analyzer"].has_key is True
    assert res.task_models["analyzer"].masked_key == "sk-or-ta...8888"
    assert res.task_models["interviewer"].model == "qwen3-1.7b"


def test_resolved_jev_base_url_follows_llm_host_without_ryan_a1(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Default OpenJev URL co-locates at :8081 on the active LLM host (never ryan-a1)."""
    monkeypatch.setattr(config_mod, "USER_CONFIG_PATH", tmp_path / "missing.json")
    monkeypatch.delenv("JEV_BASE_URL", raising=False)
    monkeypatch.delenv("OPENAI_BASE_URL", raising=False)

    # 1. Self-hosted OpenAI-compatible server -> same host on :8081
    s_vpn = Settings(
        _env_file=None,
        llm_provider="openai",
        openai_base_url="http://192.168.20.166:8080/v1",
    )
    assert s_vpn.resolved_jev_base_url == "http://192.168.20.166:8081"
    assert "ryan-a1" not in s_vpn.resolved_jev_base_url

    # 2. SaaS primary + self-hosted Analyzer server -> follows Analyzer host on :8081
    s_task = Settings(
        _env_file=None,
        llm_provider="openrouter",
        analyzer_base_url="http://10.8.0.5:8080/v1",
    )
    assert s_task.resolved_jev_base_url == "http://10.8.0.5:8081"

    # 3. Pure SaaS / mock fallback -> local loopback :8081 (not ryan-a1 / :8010)
    s_saas = Settings(_env_file=None, llm_provider="openrouter")
    assert s_saas.resolved_jev_base_url == "http://127.0.0.1:8081"

    # 4. Explicit JEV_BASE_URL still wins when intentionally configured
    s_explicit = Settings(
        _env_file=None,
        llm_provider="openai",
        openai_base_url="http://192.168.20.166:8080/v1",
        jev_base_url="https://openjev.internal:9000/",
    )
    assert s_explicit.resolved_jev_base_url == "https://openjev.internal:9000"


def test_openrouter_and_groq_api_keys_resolve_from_env(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """OPENROUTER_API_KEY and GROQ_API_KEY (e.g. from OCI Vault) must load and resolve cleanly."""
    monkeypatch.setattr(config_mod, "USER_CONFIG_PATH", tmp_path / "missing.json")
    for env_name in (
        "OPENAI_API_KEY",
        "ANTHROPIC_API_KEY",
        "GEMINI_API_KEY",
        "OPENROUTER_API_KEY",
        "GROQ_API_KEY",
        "LLM_PROVIDER",
    ):
        monkeypatch.delenv(env_name, raising=False)

    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-v1-vaultsecret1234")
    s_or = Settings(_env_file=None)
    assert s_or.openrouter_api_key == "sk-or-v1-vaultsecret1234"
    assert s_or.resolve_provider() == "openrouter"
    assert s_or.get_provider_api_key("openrouter") == "sk-or-v1-vaultsecret1234"

    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.setenv("GROQ_API_KEY", "gsk_vaultsecret5678")
    s_groq = Settings(_env_file=None)
    assert s_groq.groq_api_key == "gsk_vaultsecret5678"
    assert s_groq.resolve_provider() == "groq"
    assert s_groq.get_provider_api_key("groq") == "gsk_vaultsecret5678"

    s_groq.apply_provider_update(
        provider="openrouter",
        api_key="sk-or-updated-9999",
        model="google/gemma-4-26b-a4b-it:free",
    )
    assert s_groq.get_provider_api_key("openrouter") == "sk-or-updated-9999"
    assert s_groq.openrouter_model == "google/gemma-4-26b-a4b-it:free"


def test_pacer_settings_load_from_env(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Burst (B) and interval (T) pacer knobs load cleanly from env / .env files."""
    monkeypatch.setattr(config_mod, "USER_CONFIG_PATH", tmp_path / "missing.json")
    for name in (
        "AUTH_RATE_LIMIT_BURST",
        "AUTH_RATE_LIMIT_INTERVAL_SECONDS",
        "FREE_TIER_TURN_PACER_BURST",
        "FREE_TIER_TURN_PACER_INTERVAL_SECONDS",
        "GLOBAL_LLM_PACER_BURST",
        "GLOBAL_LLM_PACER_INTERVAL_SECONDS",
    ):
        monkeypatch.delenv(name, raising=False)

    dotenv_path = tmp_path / ".env"
    dotenv_path.write_text(
        "\n".join(
            [
                "AUTH_RATE_LIMIT_BURST=1",
                "AUTH_RATE_LIMIT_INTERVAL_SECONDS=25.5",
                "FREE_TIER_TURN_PACER_BURST=2",
                "FREE_TIER_TURN_PACER_INTERVAL_SECONDS=12.0",
                "GLOBAL_LLM_PACER_BURST=8",
                "GLOBAL_LLM_PACER_INTERVAL_SECONDS=1.5",
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    loaded = Settings(_env_file=dotenv_path)
    assert loaded.auth_rate_limit_burst == 1
    assert loaded.auth_rate_limit_interval_seconds == 25.5
    assert loaded.free_tier_turn_pacer_burst == 2
    assert loaded.free_tier_turn_pacer_interval_seconds == 12.0
    assert loaded.global_llm_pacer_burst == 8
    assert loaded.global_llm_pacer_interval_seconds == 1.5


def test_object_storage_settings_load_from_env(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """All nine OBJECT_STORAGE_* knobs load cleanly from `.env` and process env."""
    monkeypatch.setattr(config_mod, "USER_CONFIG_PATH", tmp_path / "missing.json")
    env_names = (
        "OBJECT_STORAGE_PROVIDER",
        "OBJECT_STORAGE_ENDPOINT",
        "OBJECT_STORAGE_REGION",
        "OBJECT_STORAGE_BUCKET",
        "OBJECT_STORAGE_ACCESS_KEY_ID",
        "OBJECT_STORAGE_SECRET_ACCESS_KEY",
        "OBJECT_STORAGE_LOCAL_DIR",
        "OBJECT_STORAGE_MAX_BYTES",
        "OBJECT_STORAGE_URL_TTL_SECONDS",
    )
    for name in env_names:
        monkeypatch.delenv(name, raising=False)

    dotenv_path = tmp_path / ".env"
    dotenv_path.write_text(
        "\n".join(
            [
                "OBJECT_STORAGE_PROVIDER=oci_s3",
                "OBJECT_STORAGE_ENDPOINT=https://ns.compat.objectstorage.ap-singapore-1"
                ".oraclecloud.com",
                "OBJECT_STORAGE_REGION=ap-singapore-1",
                "OBJECT_STORAGE_BUCKET=dojo-uploads",
                "OBJECT_STORAGE_ACCESS_KEY_ID=from-dotenv-key",
                "OBJECT_STORAGE_SECRET_ACCESS_KEY=from-dotenv-secret",
                "OBJECT_STORAGE_LOCAL_DIR=/var/lib/dojo/uploads",
                "OBJECT_STORAGE_MAX_BYTES=2048",
                "OBJECT_STORAGE_URL_TTL_SECONDS=120",
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    loaded = Settings(_env_file=dotenv_path)
    assert loaded.object_storage_provider == "oci_s3"
    assert loaded.object_storage_endpoint.endswith("oraclecloud.com")
    assert loaded.object_storage_region == "ap-singapore-1"
    assert loaded.object_storage_bucket == "dojo-uploads"
    assert loaded.object_storage_access_key_id == "from-dotenv-key"
    assert loaded.object_storage_secret_access_key == "from-dotenv-secret"  # noqa: S105
    assert loaded.object_storage_local_dir == "/var/lib/dojo/uploads"
    assert loaded.object_storage_max_bytes == 2048
    assert loaded.object_storage_url_ttl_seconds == 120

    # Process env beats `.env`, and the safe defaults hold when nothing is configured.
    monkeypatch.setenv("OBJECT_STORAGE_PROVIDER", "local")
    monkeypatch.setenv("OBJECT_STORAGE_MAX_BYTES", "4194304")
    from_env = Settings(_env_file=dotenv_path)
    assert from_env.object_storage_provider == "local"
    assert from_env.object_storage_max_bytes == 4194304

    for name in env_names:
        monkeypatch.delenv(name, raising=False)
    defaults = Settings(_env_file=tmp_path / "missing.env")
    assert defaults.object_storage_provider == "local"
    assert defaults.object_storage_local_dir == "data/uploads"
    assert defaults.object_storage_max_bytes == 4_194_304
    assert defaults.object_storage_url_ttl_seconds == 300
    assert defaults.object_storage_endpoint == ""
