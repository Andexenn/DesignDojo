"""Demo session seeding (issue #12): start a session already at a fixture stage."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from designdojo.core.auth import create_guest_token
from designdojo.loaders.demo_sessions import (
    DEMO_STAGES,
    list_demo_stages,
    load_demo_state,
)

TEST_AUTH_SECRET = "demo-test-secret"  # noqa: S105 - test-only signing secret
GUEST_HEADERS = {
    "Authorization": "Bearer "
    + create_guest_token(
        guest_id="demo-guest", secret=TEST_AUTH_SECRET, ttl_seconds=3600
    )
}

REPO_ROOT = Path(__file__).resolve().parents[2]
FIXTURES_FILE = REPO_ROOT / "data" / "fixtures" / "states.json"
PACKAGED_DEMO_FILE = (
    Path(__file__).resolve().parents[1] / "src" / "designdojo" / "data" / "demo_states.json"
)


def _fixtures_by_id(path: Path) -> dict[str, dict]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    return {item["fixture_id"]: item for item in payload["fixtures"]}


def test_demo_stages_are_the_four_supported_stages() -> None:
    assert DEMO_STAGES == (
        "mid_clarifying",
        "requirements_complete",
        "deep_dive",
        "wrap_ready",
    )
    assert list_demo_stages() == list(DEMO_STAGES)


def test_packaged_demo_states_do_not_drift_from_eval_fixtures() -> None:
    source = _fixtures_by_id(FIXTURES_FILE)
    packaged = _fixtures_by_id(PACKAGED_DEMO_FILE)

    for stage, fixture_id in {
        "mid_clarifying": "state_mid_clarifying",
        "requirements_complete": "state_requirements_complete",
        "deep_dive": "state_deep_dive",
        "wrap_ready": "state_wrap_ready",
    }.items():
        assert fixture_id in packaged, f"missing demo fixture for {stage}"
        assert packaged[fixture_id]["state"] == source[fixture_id]["state"]


def test_load_demo_state_returns_the_fixture_state() -> None:
    state = load_demo_state("wrap_ready")
    assert state["stage"] == "DEEP_DIVE"
    assert state["turnCount"] == 14
    assert len(state["requirements"]["functional"]) == 3


def test_load_demo_state_rejects_unknown_stage() -> None:
    with pytest.raises(ValueError):
        load_demo_state("not-a-stage")


# ---------------------------------------------------------------------------
# Seeded session start
# ---------------------------------------------------------------------------

DEMO_EXPECTATIONS = {
    "mid_clarifying": ("CLARIFYING", 4, 1, 0, 0),
    "requirements_complete": ("CLARIFYING", 6, 3, 2, 2),
    "deep_dive": ("DEEP_DIVE", 8, 2, 2, 2),
    "wrap_ready": ("DEEP_DIVE", 14, 3, 2, 2),
}


def _service(tmp_path: Path):
    from designdojo.graph.checkpointer import InterviewCheckpointer
    from designdojo.services.interview_service import InterviewService

    return InterviewService(
        checkpointer=InterviewCheckpointer(db_path=str(tmp_path / "interviews.db"))
    )


@pytest.mark.parametrize("stage", DEMO_STAGES)
def test_start_interview_seeds_each_fixture_stage(tmp_path: Path, stage: str) -> None:
    svc = _service(tmp_path)
    started = svc.start_interview(problem_id="url-shortener", demo_stage=stage)
    state = started.state

    expected_stage, expected_turn, f_count, nf_count, scale_count = DEMO_EXPECTATIONS[stage]
    assert state.stage == expected_stage
    assert state.turnCount == expected_turn
    assert len(state.requirements.functional) == f_count
    assert len(state.requirements.nonFunctional) == nf_count
    assert len(state.requirements.scaleEstimates) == scale_count
    assert state.demo_stage == stage

    # Freshly sampled session fields are overlaid on the frozen fixture template.
    assert state.problem == "url-shortener"
    assert state.target_belt
    assert state.session_belt_ceiling
    assert state.session_params
    assert state.difficulty_breakdown

    # The seeded opening is unmistakably marked in the transcript.
    assert state.messages
    marker = state.messages[0]
    assert marker.role == "system"
    assert marker.sender == "system"
    assert "DEMO SESSION" in marker.content
    assert stage in marker.content

    assert svc.is_demo_session(started.session_id) is True
    assert state.route["turn_metrics"]["total_tokens"] == 0


def test_start_interview_normal_session_is_not_demo(tmp_path: Path) -> None:
    svc = _service(tmp_path)
    started = svc.start_interview(problem_id="url-shortener")

    assert started.state.demo_stage is None
    assert started.state.stage == "CLARIFYING"
    assert started.state.turnCount == 1
    assert svc.is_demo_session(started.session_id) is False
    assert svc.is_demo_session("missing-session") is False


def test_start_interview_unknown_demo_stage_is_400() -> None:
    from designdojo.main import app
    from fastapi.testclient import TestClient

    client = TestClient(app)
    response = client.post(
        "/interview/start",
        json={"problem": "url-shortener", "demo_stage": "not-a-stage"},
    )
    assert response.status_code == 400
    assert "demo stage" in response.json()["detail"].lower()


# ---------------------------------------------------------------------------
# Free-tier quota exclusion
# ---------------------------------------------------------------------------


def _cloud_app(tmp_path: Path, **overrides):
    from designdojo.config import Settings
    from designdojo.core.dependencies import (
        get_checkpointer,
        get_config_service,
        get_settings,
    )
    from designdojo.graph.checkpointer import InterviewCheckpointer
    from designdojo.main import create_app
    from designdojo.services.config_service import ConfigService
    from designdojo.services.interview_service import InterviewService

    cloud_settings = Settings(
        _env_file=None,
        deployment_mode="cloud",
        llm_provider="mock",
        auth_jwt_secret=TEST_AUTH_SECRET,
        jev_mode="off",
        free_tier_sessions_per_hour=1,
        free_tier_turns_per_hour=1,
        **overrides,
    )
    chk = InterviewCheckpointer(db_path=str(tmp_path / "interviews.db"))
    cfg_svc = ConfigService(settings=cloud_settings, config_path=tmp_path / "config.json")
    test_app = create_app(custom_settings=cloud_settings)
    test_app.state.interview_service = InterviewService(checkpointer=chk)
    test_app.dependency_overrides[get_settings] = lambda: cloud_settings
    test_app.dependency_overrides[get_checkpointer] = lambda: chk
    test_app.dependency_overrides[get_config_service] = lambda: cfg_svc
    return test_app


@pytest.mark.asyncio
async def test_demo_start_skips_sessions_quota_while_normal_start_consumes_it(
    tmp_path: Path,
) -> None:
    import httpx
    from designdojo.core.rate_limiter import free_tier_rate_limiter

    test_app = _cloud_app(tmp_path)
    ip = {"X-Forwarded-For": "198.51.100.7"}

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=test_app), base_url="http://test"
    ) as client:
        free_tier_rate_limiter.reset()
        demo = await client.post(
            "/interview/start",
            headers={**ip, **GUEST_HEADERS},
            json={"problem": "url-shortener", "demo_stage": "mid_clarifying"},
        )
        assert demo.status_code == 200

        # The demo start did not spend the single sessions slot.
        normal = await client.post(
            "/interview/start", headers={**ip, **GUEST_HEADERS}, json={"problem": "url-shortener"}
        )
        assert normal.status_code == 200

        # The normal start did spend it.
        blocked = await client.post(
            "/interview/start", headers={**ip, **GUEST_HEADERS}, json={"problem": "url-shortener"}
        )
        assert blocked.status_code == 429


@pytest.mark.asyncio
async def test_demo_turn_skips_turns_quota_while_normal_turn_consumes_it(
    tmp_path: Path,
) -> None:
    import httpx
    from designdojo.core.rate_limiter import free_tier_rate_limiter

    test_app = _cloud_app(tmp_path)
    ip = {"X-Forwarded-For": "198.51.100.8"}

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=test_app), base_url="http://test"
    ) as client:
        free_tier_rate_limiter.reset()
        demo = await client.post(
            "/interview/start",
            headers={**ip, **GUEST_HEADERS},
            json={"problem": "url-shortener", "demo_stage": "mid_clarifying"},
        )
        demo_sid = demo.json()["session_id"]

        # Two demo turns both pass even though the hourly cap is one.
        for i in range(2):
            turn = await client.post(
                "/interview/turn",
                headers={**ip, **GUEST_HEADERS},
                json={"session_id": demo_sid, "user_message": f"Demo question {i}?"},
            )
            assert turn.status_code == 200

    # A normal session still spends the turns slot.
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=test_app), base_url="http://test"
    ) as client:
        free_tier_rate_limiter.reset()
        normal = await client.post(
            "/interview/start",
            headers={**ip, **GUEST_HEADERS},
            json={"problem": "url-shortener"},
        )
        normal_sid = normal.json()["session_id"]

        first = await client.post(
            "/interview/turn",
            headers={**ip, **GUEST_HEADERS},
            json={"session_id": normal_sid, "user_message": "Normal question 1?"},
        )
        assert first.status_code == 200

        second = await client.post(
            "/interview/turn",
            headers={**ip, **GUEST_HEADERS},
            json={"session_id": normal_sid, "user_message": "Normal question 2?"},
        )
        assert second.status_code == 429


# ---------------------------------------------------------------------------
# Wrap-ready demo reaches the scorecard on the first turn
# ---------------------------------------------------------------------------


def test_wrap_ready_demo_scores_a_belt_on_first_turn(tmp_path: Path) -> None:
    from designdojo.models.state import TurnRequest

    svc = _service(tmp_path)
    started = svc.start_interview(problem_id="url-shortener", demo_stage="wrap_ready")
    assert started.state.demo_stage == "wrap_ready"

    result = svc.submit_turn(
        TurnRequest(
            session_id=started.session_id,
            user_message="Alright, wrap it up and give me the verdict.",
        )
    )

    card = result.state.finalScorecard
    assert card is not None
    assert card.belt in {"white", "yellow", "green", "blue", "black"}
    assert card.status in {"complete", "provisional"}
    assert result.state.stage == "WRAP_UP"


# ---------------------------------------------------------------------------
# Observability statistics exclude demo traffic
# ---------------------------------------------------------------------------


def test_trace_stats_exclude_demo_sessions_but_list_keeps_them(tmp_path: Path) -> None:
    from designdojo.observability.models import Trace
    from designdojo.observability.store import LocalTraceStore

    store = LocalTraceStore(db_path=Path(tmp_path) / "traces.db")
    store.save_trace(
        Trace(
            session_id="real",
            turn_number=1,
            provider="mock",
            active_speaker="analyst",
            prompt_tokens=10,
            completion_tokens=5,
        )
    )
    store.save_trace(
        Trace(
            session_id="demo",
            turn_number=1,
            provider="mock",
            active_speaker="analyst",
            prompt_tokens=100,
            completion_tokens=50,
            demo_session=True,
        )
    )

    stats = store.get_stats()
    assert stats["total_traces"] == 1
    assert stats["total_tokens"] == 15
    assert stats["total_prompt_tokens"] == 10
    assert stats["total_completion_tokens"] == 5
    assert stats["speakers"] == {"analyst": 1}
    assert stats["providers"] == {"mock": 1}

    # Demo traces stay inspectable in the list view.
    assert len(store.list_traces()) == 2
