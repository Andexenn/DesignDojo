from fastapi.testclient import TestClient

from app.main import app
from app.models.state import InterviewState

client = TestClient(app)


def test_health():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "healthy"}


def test_list_problems():
    response = client.get("/interview/problems")
    assert response.status_code == 200
    problems = response.json().get("problems", [])
    assert "url-shortener" in problems
    assert "notification-service" in problems
    assert "news-feed" in problems


def test_start_interview_invalid_problem():
    response = client.post("/interview/start", json={"problem": "non-existent-problem"})
    assert response.status_code == 400


def test_interview_lifecycle_and_checkpointer():
    # 1. Start interview on URL Shortener
    start_resp = client.post("/interview/start", json={"problem": "url-shortener"})
    assert start_resp.status_code == 200
    data = start_resp.json()

    session_id = data["session_id"]
    assert session_id is not None
    assert "Requirements Analyst" in data["message"]

    state = InterviewState.model_validate(data["state"])
    assert state.problem == "url-shortener"
    assert state.stage == "CLARIFYING"
    assert state.turnCount == 1
    assert state.lastSpeaker == "analyst"
    assert state.speakingTurns["analyst"] == 1

    # 2. Check resume / state retrieval before any turn
    get_resp = client.get(f"/interview/{session_id}")
    assert get_resp.status_code == 200
    fetched_data = get_resp.json()
    assert fetched_data["session_id"] == session_id
    assert fetched_data["state"]["turnCount"] == 1
    assert len(fetched_data["checkpoints"]) == 1

    # 3. Submit a user turn
    turn_msg = (
        "We expect 100M URLs per month with a 10:1 read/write ratio. "
        "Let's use Redis for caching."
    )
    turn_resp = client.post(
        "/interview/turn",
        json={
            "session_id": session_id,
            "user_message": turn_msg,
            "whiteboard": "Client -> Load Balancer -> API Service -> DB",
        },
    )
    assert turn_resp.status_code == 200
    turn_data = turn_resp.json()

    updated_state = InterviewState.model_validate(turn_data["state"])
    assert updated_state.turnCount == 2
    assert "Redis" in updated_state.componentsMentioned
    assert "Client -> Load Balancer" in updated_state.whiteboard

    # 4. Verify checkpointer updated to turn 2
    resume_resp = client.get(f"/interview/{session_id}")
    assert resume_resp.status_code == 200
    resumed_data = resume_resp.json()
    assert resumed_data["state"]["turnCount"] == 2
    assert len(resumed_data["checkpoints"]) == 2
