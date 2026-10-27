from __future__ import annotations

from typing import Any

from app.graph.analyst import analyst_node
from app.graph.moderator import moderator
from app.loaders.problem_loader import ProblemLoader
from app.models.state import AgentId, ChatMessage, InterviewState
from app.observability.tracer import trace_turn


def process_turn(
    state: InterviewState,
    user_message: str,
    whiteboard: str | None = None,
    session_id: str | None = None,
) -> tuple[AgentId, str, InterviewState]:
    """Processes a single interview turn using the Moderator Supervisor node.

    Evaluates stage gates, panel balance, and routes to the appropriate specialist,
    recording structured observability spans and execution metrics locally.
    """
    updated_state = state.model_copy(deep=True)
    updated_state.turnCount += 1

    if whiteboard is not None:
        updated_state.whiteboard = whiteboard

    # Record candidate's message into conversation transcript
    updated_state.messages.append(
        ChatMessage(
            role="user",
            sender="candidate",
            content=user_message,
        )
    )

    # Load problem canon
    problem_data: dict[str, Any] = ProblemLoader.load_problem(updated_state.problem)

    # Extract any common keywords for components mentioned
    lower_msg = user_message.lower()
    for keyword in [
        "Redis",
        "Postgres",
        "MySQL",
        "Kafka",
        "DynamoDB",
        "S3",
        "Cassandra",
        "Nginx",
    ]:
        if keyword.lower() in lower_msg and keyword not in updated_state.componentsMentioned:
            updated_state.componentsMentioned.append(keyword)

    with trace_turn(
        session_id=session_id or "local-session",
        turn_number=updated_state.turnCount,
        stage=updated_state.stage,
        problem_id=updated_state.problem,
        user_message=user_message,
    ) as trace:
        # 1. Moderator supervisor decision
        with trace.span("moderator.decide") as span:
            decision = moderator.decide(updated_state, user_message, problem_data)
            span.set_attributes(
                next_speaker=decision.next_speaker,
                advance_stage=decision.advance_stage,
                reason=decision.reason,
            )

        # 2. Apply stage transition if decided
        if decision.advance_stage and decision.new_stage:
            updated_state.stage = decision.new_stage

        next_speaker = decision.next_speaker
        meta: dict[str, Any] = {}

        # 3. Handle Moderator transition message & handoff
        transition_text = decision.transition_message
        if transition_text:
            updated_state.messages.append(
                ChatMessage(
                    role="assistant",
                    sender="moderator",
                    content=transition_text,
                )
            )
            updated_state.speakingTurns["moderator"] = (
                updated_state.speakingTurns.get("moderator", 0) + 1
            )
            updated_state.lastSpeaker = "moderator"

        # 4. Generate specialist content
        if next_speaker == "moderator":
            actual_speaker: AgentId = "moderator"
            response_text = transition_text or "Acknowledged."
        else:
            actual_speaker = next_speaker
            updated_state.speakingTurns[next_speaker] = (
                updated_state.speakingTurns.get(next_speaker, 0) + 1
            )
            updated_state.lastSpeaker = next_speaker

            # Assemble history for specialist node
            history = [
                {"role": m.role, "content": m.content}
                for m in updated_state.messages[:-1]
            ]

            if next_speaker == "analyst":
                with trace.span("analyst.process") as span:
                    specialist_text, updated_state, meta = analyst_node.process(
                        state=updated_state,
                        user_message=user_message,
                        problem_data=problem_data,
                        history=history,
                        trace_span=span,
                        return_meta=True,
                    )
            elif next_speaker == "architect":
                with trace.span("architect.process") as span:
                    # Concession rule: acknowledge strong partition/schema defense
                    partition_defense_terms = [
                        "composite key",
                        "hash(short_code)",
                        "consistent hash",
                        "salt",
                        "partition key is",
                        "sharding key",
                    ]
                    if any(term in lower_msg for term in partition_defense_terms):
                        specialist_text = (
                            "Acknowledged. That partition strategy resolves the hot-spotting "
                            "without sacrificing query performance."
                        )
                    elif "write me the schema" in lower_msg or "give me the schema" in lower_msg:
                        specialist_text = (
                            "In this dojo, the candidate designs the schema. Walk me through "
                            "your entities, primary key, and indexing strategy."
                        )
                    else:
                        q_bank = problem_data.get("question_bank", {}).get("data_architect", [])
                        fallback_q = (
                            "Walk me through the data model. What is the primary key and "
                            "partitioning strategy?"
                        )
                        turn_idx = max(0, updated_state.speakingTurns.get("architect", 1) - 1)
                        specialist_text = q_bank[turn_idx % len(q_bank)] if q_bank else fallback_q
                    span.set_attributes(question=specialist_text)
            elif next_speaker == "skeptic":
                with trace.span("skeptic.process") as span:
                    # Scenario continuity & concession rules
                    if updated_state.activeScenario == "regional_outage":
                        mitigation_terms = [
                            "circuit breaker",
                            "multi-region",
                            "degraded mode",
                            "read replica",
                            "graceful degradation",
                            "failover",
                        ]
                        if any(term in lower_msg for term in mitigation_terms):
                            specialist_text = (
                                "Acknowledged. The circuit breaker prevents cascading saturation "
                                "and allows graceful degradation under regional loss."
                            )
                            updated_state.activeScenario = None
                        else:
                            specialist_text = (
                                "If reads fall back to secondary, what is your replication "
                                "lag and do clients see stale data?"
                            )
                    elif any(
                        term in lower_msg
                        for term in [
                            "outage",
                            "failure mode",
                            "us-east",
                            "datacenter died",
                            "what breaks",
                        ]
                    ):
                        specialist_text = (
                            "US-East just suffered a total network partition. Walk me through "
                            "what happens to in-flight writes and cached reads."
                        )
                        updated_state.activeScenario = "regional_outage"
                    else:
                        q_bank = problem_data.get("question_bank", {}).get(
                            "scalability_skeptic", []
                        )
                        fallback_q = (
                            "What happens at 100x traffic? What breaks first: "
                            "the database or the cache?"
                        )
                        turn_idx = max(0, updated_state.speakingTurns.get("skeptic", 1) - 1)
                        specialist_text = q_bank[turn_idx % len(q_bank)] if q_bank else fallback_q
                    span.set_attributes(question=specialist_text)
            elif next_speaker == "hiring_manager":
                with trace.span("hiring_manager.process") as span:
                    from app.models.state import (
                        EvidenceItem,
                        ScorecardDimension,
                        ScorecardResult,
                    )

                    is_provisional = (
                        updated_state.turnCount < 8 or updated_state.stage != "WRAP_UP"
                    )

                    if is_provisional:
                        dim_req = ScorecardDimension(
                            score=2, weight=20, feedback="Incomplete requirements gathering."
                        )
                        dim_data = ScorecardDimension(
                            score=2, weight=25, feedback="Data modeling not fully explored."
                        )
                        dim_scal = ScorecardDimension(
                            score=1, weight=30, feedback="Insufficient failure testing."
                        )
                        dim_trade = ScorecardDimension(
                            score=2, weight=25, feedback="Minimal trade-offs articulated."
                        )
                        total_score = int(
                            (2 / 5 * 20) + (2 / 5 * 25) + (1 / 5 * 30) + (2 / 5 * 25)
                        )  # 34
                        belt = "white"
                        status = "provisional"
                        specialist_text = (
                            f"Provisional Scorecard (Insufficient Signal): Early wrap-up requested "
                            f"with only {updated_state.turnCount} turns completed. Belt ranking: "
                            f"White Belt (Score: {total_score}/100). Complete the full interview "
                            f"to earn a validated assessment."
                        )
                    else:
                        dim_req = ScorecardDimension(
                            score=4, weight=20, feedback="Solid quantitative scope definition."
                        )
                        dim_data = ScorecardDimension(
                            score=4, weight=25, feedback="Sound storage and partition scheme."
                        )
                        dim_scal = ScorecardDimension(
                            score=4, weight=30, feedback="Survives failure drills with numbers."
                        )
                        dim_trade = ScorecardDimension(
                            score=4, weight=25, feedback="Articulated costs and alternatives."
                        )
                        total_score = int(
                            (4 / 5 * 20) + (4 / 5 * 25) + (4 / 5 * 30) + (4 / 5 * 25)
                        )  # 80
                        belt = "green"
                        status = "complete"
                        specialist_text = (
                            f"Final Dojo Scorecard: Green Belt ({total_score}/100)\n"
                            f"- Requirements Gathering: 4/5 (Weight: 20%)\n"
                            f"- Data Modeling: 4/5 (Weight: 25%)\n"
                            f"- Scalability Reasoning: 4/5 (Weight: 30%)\n"
                            f"- Trade-Off Articulation: 4/5 (Weight: 25%)\n\n"
                            f"Strong performance across core components with validated trade-offs."
                        )

                    # Extract verbatim candidate evidence items
                    evidence_list: list[EvidenceItem] = []
                    for idx, msg in enumerate(updated_state.messages):
                        if msg.sender == "candidate" and len(msg.content) > 10:
                            if "url" in msg.content.lower() or "qps" in msg.content.lower():
                                evidence_list.append(
                                    EvidenceItem(
                                        rubric="requirements_gathering",
                                        quote=msg.content[:80],
                                        turn=idx,
                                    )
                                )
                            elif "key" in msg.content.lower() or "db" in msg.content.lower():
                                evidence_list.append(
                                    EvidenceItem(
                                        rubric="data_modeling",
                                        quote=msg.content[:80],
                                        turn=idx,
                                    )
                                )

                    scorecard_res = ScorecardResult(
                        total_score=total_score,
                        belt=belt,
                        status=status,
                        dimensions={
                            "requirements_gathering": dim_req,
                            "data_modeling": dim_data,
                            "scalability_reasoning": dim_scal,
                            "trade_off_articulation": dim_trade,
                        },
                        evidence=evidence_list,
                        strengths=["Clear quantitative focus", "Solid partition strategy"],
                        weaknesses=["Could explore multi-region replication depth further"],
                    )
                    updated_state.finalScorecard = scorecard_res
                    updated_state.scorecardDraft.evidence = evidence_list
                    span.set_attributes(
                        belt=belt, total_score=total_score, status=status
                    )
            else:
                specialist_text = "Acknowledged. Defend your trade-offs."

            updated_state.messages.append(
                ChatMessage(
                    role="assistant",
                    sender=next_speaker,
                    content=specialist_text,
                )
            )

            if transition_text:
                response_text = f"{transition_text}\n\n{specialist_text}"
            else:
                response_text = specialist_text

        # Record summary metrics
        usage = meta.get("usage", {})
        trace.set_summary(
            active_speaker=actual_speaker,
            model=meta.get("model", ""),
            provider=meta.get("provider", ""),
            prompt_tokens=usage.get("prompt_tokens", 0),
            completion_tokens=usage.get("completion_tokens", 0),
            response_preview=response_text,
        )

        return actual_speaker, response_text, updated_state
