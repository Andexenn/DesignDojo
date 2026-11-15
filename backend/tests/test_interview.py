from fastapi.testclient import TestClient

from designdojo.main import app
from designdojo.models.state import InterviewState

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
        "We expect 100M URLs per month with a 10:1 read/write ratio. Let's use Redis for caching."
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

    # 4. Verify checkpointer updated to turn 2 and messages transcript populated
    resume_resp = client.get(f"/interview/{session_id}")
    assert resume_resp.status_code == 200
    resumed_data = resume_resp.json()
    assert resumed_data["state"]["turnCount"] == 2
    assert len(resumed_data["checkpoints"]) == 2

    # Verify conversation transcript history
    saved_messages = resumed_data["state"]["messages"]
    assert len(saved_messages) >= 3
    assert saved_messages[0]["sender"] == "analyst"
    assert saved_messages[1]["sender"] == "candidate"
    assert saved_messages[1]["content"] == turn_msg


def test_specialist_question_bank_rotates():
    """Verifies that Architect and Skeptic do not repeat the same question on every turn."""
    from designdojo.graph.builder import process_turn

    state = InterviewState(
        problem="url-shortener",
        stage="DEEP_DIVE",
        turnCount=5,
        speakingTurns={
            "moderator": 1,
            "analyst": 2,
            "architect": 0,
            "skeptic": 0,
            "hiring_manager": 0,
        },
    )

    # First architect turn via @data
    speaker1, text1, state1 = process_turn(
        state=state,
        user_message="@data what should the schema look like?",
    )
    assert speaker1 == "architect"

    # Second architect turn via @data
    speaker2, text2, state2 = process_turn(
        state=state1,
        user_message="@data how does sharding work for hot keys?",
    )
    assert speaker2 == "architect"

    # They must not repeat the exact same canned question!
    assert text1 != text2
    assert state2.speakingTurns["architect"] == 2
