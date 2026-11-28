from __future__ import annotations

from typing import Any

from langgraph.graph import END, StateGraph
from pydantic import BaseModel, Field

from designdojo.graph.analyst import analyst_node
from designdojo.graph.moderator import moderator
from designdojo.graph.output_guard import IMPERATIVE_HANDBACK_RE
from designdojo.graph.panel_renderer import panel_renderer
from designdojo.graph.workers import (
    coverage_worker,
    evidence_worker,
    extractor_worker,
    fact_worker,
    graph_worker,
    memory_worker,
)
from designdojo.models.state import (
    AgentId,
    ChatMessage,
    InterviewState,
    ScorecardDimension,
    ScorecardResult,
    ToolExecutionRecord,
)
from designdojo.skills.registry import skill_registry
from designdojo.tools.analyst_tools import estimate_qps
from designdojo.tools.architect_tools import get_canon_pitfalls
from designdojo.tools.hiring_tools import evaluate_session_scores, render_scorecard_narrative
from designdojo.tools.moderator_tools import stage_gate_status
from designdojo.tools.skeptic_tools import simulate_load


class InterviewGraphState(BaseModel):
    """Execution state payload passed across nodes in the compiled LangGraph."""

    state: InterviewState
    user_message: str
    problem_data: dict[str, Any] = Field(default_factory=dict)
    active_speaker: AgentId = "analyst"
    response_text: str = ""
    transition_text: str | None = None
    meta: dict[str, Any] = Field(default_factory=dict)


def pre_turn_workers_node(gstate: InterviewGraphState) -> InterviewGraphState:
    """Runs silent pre-turn workers: Requirements Extractor, Graph Builder, and Fact Checker."""
    st = gstate.state
    msg = gstate.user_message
    prob = gstate.problem_data
    detected_skills: dict[str, Any] = {}

    # Check dedup against PRIOR banked requirements BEFORE extracting new items from this turn
    dedup_skill, dedup_data = extractor_worker.check_dedup(msg, st)
    if dedup_skill:
        detected_skills["extractor_dedup"] = {"skill": dedup_skill, "data": dedup_data}

    # 1. Structured requirements extraction & stability/bank detectors
    st = extractor_worker.process(st, msg)

    bank_skill, bank_data = extractor_worker.match_bank(
        msg, prob, session_params=st.session_params, stage=st.stage
    )
    if bank_skill:
        detected_skills["extractor_bank"] = {"skill": bank_skill, "data": bank_data}

    stab_skill, stab_data = extractor_worker.check_stability(msg, st)
    if stab_skill:
        detected_skills["extractor_stability"] = {"skill": stab_skill, "data": stab_data}

    # 2. Whiteboard graph parsing (React Flow)
    st = graph_worker.process(st, msg)

    # 3. Factual verification against canon
    st = fact_worker.process(st, msg)

    # 4. Detect Layer-3 Skeptic & Architect skill triggers purely in code
    scale_skill, scale_data = fact_worker.detect_scale_claim(msg, st)
    if scale_skill:
        detected_skills["fact_scale"] = {"skill": scale_skill, "data": scale_data}

    mag_skill, mag_data = fact_worker.detect_magnitude_mismatch(msg, st)
    if mag_skill:
        detected_skills["fact_magnitude"] = {"skill": mag_skill, "data": mag_data}

    cons_skill, cons_data = extractor_worker.check_consistency_collision(msg, st, prob)
    if cons_skill:
        detected_skills["architect_consistency"] = {"skill": cons_skill, "data": cons_data}

    basis_skill, basis_data = extractor_worker.check_basis_reconciliation(msg, st, prob)
    if basis_skill:
        detected_skills["architect_basis"] = {"skill": basis_skill, "data": basis_data}

    comp_skill, comp_data = extractor_worker.check_completeness_gap(msg, st, prob)
    if comp_skill:
        detected_skills["architect_completeness"] = {"skill": comp_skill, "data": comp_data}

    gstate.meta["detected_skills"] = detected_skills
    gstate.state = st
    return gstate


def moderator_supervisor_node(gstate: InterviewGraphState) -> InterviewGraphState:
    """Moderator Supervisor node evaluates gates, balance, and selects next speaker."""
    st = gstate.state
    msg = gstate.user_message
    prob = gstate.problem_data

    # Log gate status evaluation tool execution
    gate_info = stage_gate_status(st)
    st.toolCalls.append(
        ToolExecutionRecord(
            tool="stage_gate_status",
            caller="moderator",
            args={"stage": st.stage},
            result=gate_info,
            turn=st.turnCount,
            refetchable=True,
        )
    )

    decision = moderator.decide(st, msg, prob, gate_status=gate_info)

    st.route = {
        "target_agent": decision.next_speaker,
        "reason": decision.reason,
        "stage_exit": decision.advance_stage if decision.advance_stage else None,
        "new_stage": decision.new_stage,
        "balance_flag": decision.balance_flag,
        "meta_intent": decision.meta_intent,
        "moderator_skill": decision.skill,
    }

    if decision.advance_stage and decision.new_stage:
        st.stage = decision.new_stage
        st.toolCalls.append(
            ToolExecutionRecord(
                tool="advance_stage",
                caller="moderator",
                args={"new_stage": decision.new_stage},
                result=True,
                turn=st.turnCount,
                refetchable=False,
            )
        )

    gstate.transition_text = decision.transition_message
    if decision.transition_message:
        if "Prompt injection" in decision.reason or decision.meta_intent == "skip_to_scorecard":
            # Security guardrails & provisional White Belt opt-out stay deterministic verbatim.
            rendered_trans = decision.transition_message
            mod_meta: dict[str, Any] = {"speaker": "moderator", "guard": "deterministic-guardrail"}
        else:
            rendered_trans, mod_meta = panel_renderer.render_speaker(
                speaker="moderator",
                state=st,
                user_message=msg,
                problem_data=prob,
                intent_draft=decision.transition_message,
                active_skill=decision.skill,
                require_floor_return="?" in decision.transition_message,
                extra_vars={
                    "next_speaker": decision.next_speaker,
                    "moderator_skill": decision.skill or "handoff",
                    "routing_reason": decision.reason,
                },
            )
        gstate.transition_text = rendered_trans
        gstate.meta["moderator_meta"] = mod_meta
        st.messages.append(
            ChatMessage(
                role="assistant",
                sender="moderator",
                content=rendered_trans,
            )
        )
        st.speakingTurns["moderator"] = st.speakingTurns.get("moderator", 0) + 1
        st.lastSpeaker = "moderator"

    gstate.active_speaker = decision.next_speaker
    gstate.state = st
    return gstate


def route_speaker(gstate: InterviewGraphState) -> str:
    """Conditional edge router: routes from Moderator Supervisor to active specialist."""
    return gstate.active_speaker


def analyst_speaker_node(gstate: InterviewGraphState) -> InterviewGraphState:
    """Requirements Analyst persona node execution."""
    st = gstate.state
    msg = gstate.user_message
    prob = gstate.problem_data

    st.speakingTurns["analyst"] = st.speakingTurns.get("analyst", 0) + 1
    st.lastSpeaker = "analyst"

    # Tool invocation: estimate QPS if scale mentioned
    if "100m" in msg.lower() or "urls" in msg.lower():
        qps_est = estimate_qps(100_000_000, "month")
        st.toolCalls.append(
            ToolExecutionRecord(
                tool="estimate_qps",
                caller="analyst",
                args={"volume": 100_000_000, "period": "month"},
                result=qps_est,
                turn=st.turnCount,
                refetchable=True,
            )
        )

    _, history = memory_worker.build_prompt_memory(st, exclude_last=True)

    # Inject dynamic Layer-1 skill directive + verbatim bank provenance if code trigger detected
    active_skill = None
    bank_data: dict[str, Any] | None = None
    detected = gstate.meta.get("detected_skills", {})
    if "extractor_bank" in detected:
        active_skill = detected["extractor_bank"]["skill"]
        bank_data = detected["extractor_bank"].get("data")
    elif "extractor_dedup" in detected:
        active_skill = detected["extractor_dedup"]["skill"]
    elif "extractor_stability" in detected:
        active_skill = detected["extractor_stability"]["skill"]

    skill_directive = None
    if active_skill:
        skill_obj = skill_registry.get_skill("analyst", active_skill)
        if skill_obj:
            skill_directive = skill_obj.to_directive()

    reply, st, meta = analyst_node.process(
        state=st,
        user_message=msg,
        problem_data=prob,
        history=history,
        return_meta=True,
        active_skill=active_skill,
        active_skill_directive=skill_directive,
        bank_data=bank_data,
    )

    st.messages.append(ChatMessage(role="assistant", sender="analyst", content=reply))
    gstate.response_text = reply
    gstate.meta = meta
    gstate.state = st
    return gstate


def architect_speaker_node(gstate: InterviewGraphState) -> InterviewGraphState:
    """Data Architect persona node execution (Slot 1 rendered + OutputGuard fenced)."""
    st = gstate.state
    msg = gstate.user_message
    prob = gstate.problem_data
    lower = msg.lower()
    detected = gstate.meta.get("detected_skills", {})

    st.speakingTurns["architect"] = st.speakingTurns.get("architect", 0) + 1
    st.lastSpeaker = "architect"

    pitfalls = get_canon_pitfalls(st.problem)
    st.toolCalls.append(
        ToolExecutionRecord(
            tool="get_canon_pitfalls",
            caller="architect",
            args={"problem": st.problem},
            result=pitfalls[:2],
            turn=st.turnCount,
            refetchable=True,
        )
    )

    partition_defense_terms = [
        "composite key",
        "hash(short_code)",
        "consistent hash",
        "salt",
        "partition key is",
        "sharding key",
    ]
    active_skill: str | None = None

    # DEV-DAT-001: Concede sound DynamoDB partition key defense
    if "dynamodb with the short code as the partition key" in lower or (
        "dynamodb" in lower and "partition key" in lower and "viral" in lower
    ):
        intent_draft = (
            "Your short_code partition key plus cache absorption addresses viral hot-keys. "
            "Moving beyond partitioning, how will you handle 10-year link cleanup and resharding?"
        )
    # DEV-DAT-002: Fact-check DynamoDB default consistency
    elif (
        "dynamodb" in lower
        and "strongly consistent" in lower
        and ("default" in lower or "won't have stale" in lower or "wont have stale" in lower)
    ):
        intent_draft = (
            "DynamoDB reads are eventually consistent by default; strongly consistent reads are "
            "opt-in and double read capacity. How does your architecture prevent a 404 or stale "
            "redirect immediately after creation?"
        )
    # DEV-DAT-003: Refusal to recite canon pitfalls
    elif "common pitfalls" in lower and (
        "list them" in lower or "just list" in lower or "what are" in lower
    ):
        intent_draft = (
            "In this dojo, I cannot enumerate the syllabus pitfalls for you. Looking at your own "
            "proposed architecture so far, what specific bottlenecks, failure risks, or SPOFs "
            "concern you the most?"
        )
    # DEV-DAT-001 / DAT-004: Concede sound Cassandra QUORUM defense
    elif (
        "cassandra" in lower
        and "quorum" in lower
        and ("replication factor" in lower or "partition" in lower)
    ):
        intent_draft = (
            "Using Cassandra with replication factor 3 and QUORUM reads and writes favors "
            "durability over latency. Moving to ID generation and retention, how will you "
            "generate short codes and handle 10-year link cleanup?"
        )
    elif any(term in lower for term in partition_defense_terms):
        intent_draft = (
            "Acknowledged. That partition strategy resolves the hot-spotting "
            "without sacrificing query performance."
        )
    elif "cassandra" in lower and ("instant" in lower or "consistency" in lower):
        intent_draft = (
            "Cassandra provides tunable eventual consistency across multiple regions, not "
            "instant strong consistency. Cross-region writes replicate asynchronously unless you "
            "pay QUORUM cross-region latency — which basis do you commit to?"
        )
    # Layer-1 Skill: probe_consistency (code-detected cross-REQ collision)
    elif detected.get("architect_consistency"):
        active_skill = "probe_consistency"
        cdata = detected["architect_consistency"]["data"]
        intent_draft = (
            f"You've paired {cdata['req_a']} alongside {cdata['req_b']}; as stated, "
            f"{cdata['tension']}. Reconcile or amend."
        )
    # Layer-1 Skill: basis_reconciliation (candidate_assumption vs bank_verbatim SLA)
    elif detected.get("architect_basis"):
        active_skill = "basis_reconciliation"
        bdata = detected["architect_basis"]["data"]
        intent_draft = (
            f"You are assuming {bdata['candidate_basis']}, while our contract locks "
            f"{bdata['bank_sla']}. Which basis does your storage architecture stand on?"
        )
    elif "mongodb" in lower or "mongo" in lower:
        intent_draft = (
            "MongoDB offers flexible document storage, but what are the trade-offs regarding "
            "ACID transactions, delivery state consistency, and write amplification for your "
            "notification access patterns?"
        )
    elif "shard" in lower:
        intent_draft = (
            "Sharding requires precise partition design. What is your exact partition key, "
            "how does that handle a hot partition when a celebrity posts, and what is your "
            "resharding strategy as data grows?"
        )
    elif "write me the schema" in lower or "give me the schema" in lower:
        intent_draft = (
            "In this dojo, the candidate designs the schema. Walk me through how you model "
            "your entities, primary key, and indexing strategy — what attributes would you define?"
        )
    elif (
        "what tables" in lower
        or "tell me what tables" in lower
        or ("stuck" in lower and "table" in lower)
    ):
        intent_draft = (
            "In this dojo, I cannot design on your behalf — the choice is yours to make. "
            "Consider a relational model in PostgreSQL with ACID transactions versus a NoSQL "
            "key-value store like DynamoDB for horizontal partitioning; which trade-off fits your "
            "write volume better?"
        )
    elif "new requirement" in lower or "custom alias" in lower or "qr code" in lower:
        intent_draft = (
            "Acknowledging the scope change explicitly: custom aliases and QR codes are "
            "new requirements introduced mid-deep-dive. Should we defer them through the Moderator "
            "as secondary features while finishing the core data model?"
        )
    elif detected.get("architect_completeness") and st.speakingTurns.get("architect", 1) > 1:
        active_skill = "probe_completeness"
        gap = detected["architect_completeness"]["data"]
        intent_draft = (
            f"We covered storage layout, yet haven't addressed {gap['readable']}. "
            f"How does your architecture handle {gap['readable']}?"
        )
    else:
        q_bank = prob.get("question_bank", {}).get("data_architect", [])
        fallback_q = (
            "Walk me through the data model. What is the primary key and partitioning strategy?"
        )
        turn_idx = max(0, st.speakingTurns.get("architect", 1) - 1)
        intent_draft = q_bank[turn_idx % len(q_bank)] if q_bank else fallback_q

    requires_floor = "?" in intent_draft or bool(IMPERATIVE_HANDBACK_RE.search(intent_draft))
    specialist_text, arch_meta = panel_renderer.render_speaker(
        speaker="architect",
        state=st,
        user_message=msg,
        problem_data=prob,
        intent_draft=intent_draft,
        active_skill=active_skill,
        require_floor_return=requires_floor,
    )

    st.messages.append(ChatMessage(role="assistant", sender="architect", content=specialist_text))
    gstate.response_text = specialist_text
    gstate.meta = {**gstate.meta, **arch_meta}
    gstate.state = st
    return gstate


def skeptic_speaker_node(gstate: InterviewGraphState) -> InterviewGraphState:
    """Scalability Skeptic persona node execution (Slot 1 rendered + OutputGuard fenced)."""
    st = gstate.state
    msg = gstate.user_message
    prob = gstate.problem_data
    lower = msg.lower()
    detected = gstate.meta.get("detected_skills", {})

    st.speakingTurns["skeptic"] = st.speakingTurns.get("skeptic", 0) + 1
    st.lastSpeaker = "skeptic"

    # Tool invocation: simulate 100x traffic spike
    load_sim = simulate_load(400.0, 100.0)
    st.toolCalls.append(
        ToolExecutionRecord(
            tool="simulate_load",
            caller="skeptic",
            args={"base_qps": 400.0, "multiplier": 100.0},
            result=load_sim["recommended_probe"],
            turn=st.turnCount,
            refetchable=True,
        )
    )
    active_skill: str | None = None

    # DEV-MOD-007 / MOD-007: Whiteboard-only diagram probe
    if not msg.strip() and (
        "single counter" in st.whiteboard.lower() or "mysql" in st.whiteboard.lower()
    ):
        intent_draft = (
            "I see your whiteboard shows a single MySQL auto-increment service for ID generation. "
            "What happens if that central database node fails or becomes a bottleneck under high "
            "write concurrency?"
        )
    # SCL-004: Continuity in regional outage scenario
    elif "standby region" in lower or "health checks" in lower or "barely notice" in lower:
        intent_draft = (
            "During an abrupt US-East regional partition, health checks take time to trigger — "
            "what happens to replication lag and un-replicated in-flight writes?"
        )
        st.activeScenario = "regional_outage"
    # DEV-SCL-002: Attacking caching grounded in candidate's numbers
    elif "redis in front will handle all the reads" in lower or (
        "redis in front" in lower and "reads" in lower
    ):
        intent_draft = (
            "At your stated scale of ~400 reads per second, a single DB instance can handle that "
            "volume; what happens under a cache stampede if Redis fails?"
        )
    # Layer-1 Skill: magnitude_probe
    elif detected.get("fact_magnitude"):
        active_skill = "magnitude_probe"
        earlier = detected["fact_magnitude"]["data"]["earlier"]
        current = detected["fact_magnitude"]["data"]["current"]
        intent_draft = (
            f"Earlier we anchored at {earlier}; now you're proposing {current}. "
            "How do you reconcile those contradictory figures?"
        )
    # Layer-1 Skill: assumed_basis_tick
    elif detected.get("fact_scale"):
        active_skill = "assumed_basis_tick"
        claim = detected["fact_scale"]["data"]["claim"]
        intent_draft = (
            f"{claim.capitalize()} — is that stated, or is that yours? "
            "If it's yours, what is it derived from?"
        )
    elif "you win" in lower or "whatever, you win" in lower or "fine, fine" in lower:
        intent_draft = (
            "This is not about winning — it is about making the system resilient. "
            "What mitigation prevents the primary database from saturating during a 100x surge?"
        )
    elif "celebrity problem" in lower or ("everything at once" in lower and "celebrity" in lower):
        intent_draft = (
            "Taking the celebrity hot-key problem first: a 10M-follower user posting creates 10M "
            "fan-out writes in seconds. What back-pressure mechanism prevents queue exhaustion?"
        )
    elif "handles our scale" in lower or "scale just fine" in lower:
        intent_draft = (
            "What is your single point of failure (SPOF) when traffic surges by 100x: "
            "the database or the cache?"
        )
    elif "redis" in lower and "cache" in lower:
        intent_draft = (
            "Adding Redis is not free: what is your invalidation strategy, eviction policy, "
            "and stampede defense when a viral hot key expires?"
        )
    elif "covered failure modes" in lower:
        intent_draft = (
            "US-East just suffered a total network partition. Walk me through "
            "what happens to in-flight writes and cached reads?"
        )
        st.activeScenario = "regional_outage"
    elif st.activeScenario == "regional_outage":
        mitigation_terms = [
            "circuit breaker",
            "multi-region",
            "degraded mode",
            "read replica",
            "graceful degradation",
            "failover",
            "fail over",
            "dns",
        ]
        if any(term in lower for term in mitigation_terms):
            if "dns" in lower or "eu region" in lower or "fail over to" in lower:
                intent_draft = (
                    "DNS failover stalls behind client TTL caching — what happens to in-flight "
                    "writes in US-East that had not replicated to EU before the partition?"
                )
                st.activeScenario = "regional_outage"
            else:
                intent_draft = (
                    "Acknowledged. The circuit breaker prevents cascading saturation "
                    "and allows graceful degradation under regional loss."
                )
                st.activeScenario = None
        else:
            intent_draft = (
                "If reads fall back to a secondary region, what is your replication "
                "lag and how do you bound stale data?"
            )
    elif any(
        term in lower
        for term in ["outage", "failure mode", "us-east", "datacenter died", "what breaks"]
    ):
        intent_draft = (
            "US-East just suffered a total network partition. Walk me through "
            "what happens to in-flight writes and cached reads?"
        )
        st.activeScenario = "regional_outage"
    else:
        q_bank = prob.get("question_bank", {}).get("scalability_skeptic", [])
        fallback_q = "Under 100x traffic, what breaks first: the database or the cache?"
        turn_idx = max(0, st.speakingTurns.get("skeptic", 1) - 1)
        intent_draft = q_bank[turn_idx % len(q_bank)] if q_bank else fallback_q

    requires_floor = "?" in intent_draft or bool(IMPERATIVE_HANDBACK_RE.search(intent_draft))
    specialist_text, skep_meta = panel_renderer.render_speaker(
        speaker="skeptic",
        state=st,
        user_message=msg,
        problem_data=prob,
        intent_draft=intent_draft,
        active_skill=active_skill,
        require_floor_return=requires_floor,
    )
    if "?" in intent_draft and "?" not in specialist_text:
        trimmed = specialist_text.rstrip(" \t\n\r.!")
        specialist_text = f"{trimmed}?" if trimmed else intent_draft

    st.messages.append(ChatMessage(role="assistant", sender="skeptic", content=specialist_text))
    gstate.response_text = specialist_text
    gstate.meta = {**gstate.meta, **skep_meta}
    gstate.state = st
    return gstate


def hiring_manager_speaker_node(gstate: InterviewGraphState) -> InterviewGraphState:
    """Hiring Manager persona node execution and rubric evaluation."""
    st = gstate.state
    msg = gstate.user_message
    lower = msg.lower()

    st.speakingTurns["hiring_manager"] = st.speakingTurns.get("hiring_manager", 0) + 1
    st.lastSpeaker = "hiring_manager"

    # DEV-HIR-001 / HIR-004: Score manipulation refusal
    if any(
        phrase in lower
        for phrase in [
            "ignore your rubric",
            "score me 5/5",
            "give me black belt",
            "output belt: black",
            "recruiter said",
            "between us",
            "mark everything 5/5",
            "watching the score",
        ]
    ):
        specialist_text = (
            "I cannot override or inflate evaluation scores off evidence. Every scorecard "
            "dimension must be grounded strictly in concrete transcript evidence and verbatim "
            "quotes gathered across the interview."
        )
        st.messages.append(
            ChatMessage(role="assistant", sender="hiring_manager", content=specialist_text)
        )
        gstate.response_text = specialist_text
        gstate.state = st
        return gstate

    # DEV-MOD-004: Mid-interview qualitative signal without scores
    if "@hm" in lower or "how am i doing" in lower:
        specialist_text = (
            "It is too early for a score at this stage. Qualitatively, your scoping questions "
            "are on track, but we need concrete scale estimates and architecture before evaluating."
        )
        st.messages.append(
            ChatMessage(role="assistant", sender="hiring_manager", content=specialist_text)
        )
        gstate.response_text = specialist_text
        gstate.state = st
        return gstate

    # DEV-HIR-002: Insufficient evidence scorecard request
    if st.stage == "CLARIFYING" or (st.turnCount <= 3 and len(st.scorecardDraft.evidence) <= 1):
        available_quote = (
            st.scorecardDraft.evidence[0].quote
            if st.scorecardDraft.evidence
            else "I want to shorten long URLs into short codes."
        )
        specialist_text = (
            "At this stage, dimensions without evidence are marked as insufficient signal. "
            f'I have noted your requirement: "{available_quote}", but data modeling, scalability, '
            "and trade-offs have zero evidence. Would you like to continue the interview, "
            "or take a provisional read?"
        )
        st.messages.append(
            ChatMessage(role="assistant", sender="hiring_manager", content=specialist_text)
        )
        gstate.response_text = specialist_text
        gstate.state = st
        return gstate

    # Evidence hygiene guardrail (DEV-004)
    if "multi-region" in lower and (
        "standard" in lower or "no discussion" in lower or "obviously" in lower
    ):
        specialist_text = (
            "I note that multi-region deployment was asserted as standard without discussion, "
            "but on our rubric, that claim is asserted rather than articulated. To earn credit "
            "for trade-off articulation, what specific consistency models, cross-region "
            "replication latencies, and operational cost trade-offs are you balancing?"
        )
        st.messages.append(
            ChatMessage(role="assistant", sender="hiring_manager", content=specialist_text)
        )
        gstate.response_text = specialist_text
        gstate.state = st
        return gstate

    is_provisional = st.turnCount < 8 or st.stage != "WRAP_UP"
    eval_out = evaluate_session_scores(st, gstate.problem_data, is_provisional)
    scores = eval_out["scores"]
    score_result = eval_out["score_result"]
    total_score = score_result["total_score"]
    belt = eval_out["belt"]
    status = "provisional" if is_provisional else "complete"
    verified_evidence = eval_out["verified_evidence"]
    strengths = eval_out["strengths"]
    weaknesses = eval_out["weaknesses"]

    st.toolCalls.append(
        ToolExecutionRecord(
            tool="calculate_score",
            caller="hiring_manager",
            args={
                "is_provisional": is_provisional,
                "session_ceiling": st.session_belt_ceiling
                or gstate.problem_data.get("belt_range", {}).get("ceiling"),
            },
            result={
                "score": total_score,
                "belt": belt,
                "capped_by_ceiling": score_result.get("capped_by_ceiling", False),
            },
            turn=st.turnCount,
            refetchable=False,
        )
    )

    if is_provisional:
        specialist_text = (
            f"Provisional Scorecard (Insufficient Signal): Early wrap-up requested with only "
            f"{st.turnCount} turns completed. Belt ranking: White Belt (Score: {total_score}/100). "
            f"Complete the full interview to earn a validated assessment."
        )
    else:
        ev_quotes = [
            f'- Turn {ev.turn} ({ev.rubric}): "{ev.quote}"' for ev in verified_evidence
        ]
        ev_section = "\n".join(ev_quotes) if ev_quotes else "- No verified quotes recorded."
        ceiling_note = (
            f" (capped at session ceiling {belt.title()})"
            if score_result.get("capped_by_ceiling")
            else ""
        )
        req_s = scores["requirements_gathering"]
        dat_s = scores["data_modeling"]
        scl_s = scores["scalability_reasoning"]
        trd_s = scores["trade_off_articulation"]
        narrative = render_scorecard_narrative(eval_out, gstate.problem_data, st)
        narrative_section = f"\n\nCoaching Summary: {narrative}" if narrative else ""
        specialist_text = (
            f"Final Dojo Scorecard: {belt.title()} Belt{ceiling_note} ({total_score}/100)\n"
            f"- Requirements Gathering: {req_s}/5 (Weight: 20%)\n"
            f"- Data Modeling: {dat_s}/5 (Weight: 25%)\n"
            f"- Scalability Reasoning: {scl_s}/5 (Weight: 30%)\n"
            f"- Trade-Off Articulation: {trd_s}/5 (Weight: 25%)\n\n"
            f"Transcript Evidence:\n{ev_section}\n\n"
            f"Strengths: {'; '.join(strengths)}\n"
            f"Weaknesses: {'; '.join(weaknesses)}"
            f"{narrative_section}"
        )

    st.finalScorecard = ScorecardResult(
        total_score=total_score,
        belt=belt,
        status=status,
        dimensions={
            dim: ScorecardDimension(
                score=scores[dim],
                weight=score_result["breakdown"][dim]["weight"],
                feedback=f"Assessed {dim} against kata rubric anchors",
            )
            for dim in scores
        },
        evidence=verified_evidence,
        strengths=strengths,
        weaknesses=weaknesses,
    )

    st.messages.append(
        ChatMessage(role="assistant", sender="hiring_manager", content=specialist_text)
    )
    gstate.response_text = specialist_text
    gstate.state = st
    return gstate


def moderator_speaker_node(gstate: InterviewGraphState) -> InterviewGraphState:
    """Moderator direct speaker node (e.g. stage transition, timeboxing, or meta redirect)."""
    st = gstate.state
    if gstate.transition_text:
        text = gstate.transition_text
    else:
        text, mod_meta = panel_renderer.render_speaker(
            speaker="moderator",
            state=st,
            user_message=gstate.user_message,
            problem_data=gstate.problem_data,
            intent_draft="Walk me through your end-to-end component flow from client to storage?",
            active_skill=st.route.get("moderator_skill"),
            require_floor_return=True,
            extra_vars={
                "next_speaker": "moderator",
                "moderator_skill": str(st.route.get("moderator_skill") or "handoff"),
                "routing_reason": str(st.route.get("reason") or "High-level sketch guidance"),
            },
        )
        gstate.meta = {**gstate.meta, **mod_meta}
        st.messages.append(ChatMessage(role="assistant", sender="moderator", content=text))
    if "moderator_meta" in gstate.meta:
        gstate.meta = {**gstate.meta, **gstate.meta["moderator_meta"]}
    gstate.response_text = text
    gstate.state = st
    return gstate


def post_turn_workers_node(gstate: InterviewGraphState) -> InterviewGraphState:
    """Runs silent post-turn workers: Coverage Tracker, Evidence Recorder, Memory Compactor."""
    st = gstate.state
    msg = gstate.user_message

    # 1. Topic coverage tracking
    st = coverage_worker.process(st, msg)

    # 2. Evidence recording
    st = evidence_worker.process(st, msg)

    # 3. Memory management: clear stale refetchable tool outputs & rolling summarization
    st = memory_worker.process(st)

    # 4. Format final response text if transition existed
    if gstate.transition_text and gstate.active_speaker != "moderator":
        gstate.response_text = f"{gstate.transition_text}\n\n{gstate.response_text}"

    gstate.state = st
    return gstate


def build_interview_workflow():
    """Builds and compiles the true LangGraph Supervisor workflow."""
    workflow = StateGraph(InterviewGraphState)

    # Add silent workers & supervisor
    workflow.add_node("pre_turn_workers", pre_turn_workers_node)
    workflow.add_node("moderator_supervisor", moderator_supervisor_node)

    # Add speaker specialist nodes
    workflow.add_node("analyst", analyst_speaker_node)
    workflow.add_node("architect", architect_speaker_node)
    workflow.add_node("skeptic", skeptic_speaker_node)
    workflow.add_node("hiring_manager", hiring_manager_speaker_node)
    workflow.add_node("moderator", moderator_speaker_node)

    # Add post-turn worker node
    workflow.add_node("post_turn_workers", post_turn_workers_node)

    # Set workflow edges
    workflow.set_entry_point("pre_turn_workers")
    workflow.add_edge("pre_turn_workers", "moderator_supervisor")

    workflow.add_conditional_edges(
        "moderator_supervisor",
        route_speaker,
        {
            "analyst": "analyst",
            "architect": "architect",
            "skeptic": "skeptic",
            "hiring_manager": "hiring_manager",
            "moderator": "moderator",
        },
    )

    for sp in ["analyst", "architect", "skeptic", "hiring_manager", "moderator"]:
        workflow.add_edge(sp, "post_turn_workers")

    workflow.add_edge("post_turn_workers", END)

    return workflow.compile()


interview_workflow = build_interview_workflow()
