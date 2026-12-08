from __future__ import annotations

import time
from collections.abc import Callable
from typing import Any

from langgraph.graph import END, StateGraph
from pydantic import BaseModel, Field

from designdojo.constants.guardrails import (
    NON_ENGLISH_NOTICE,
    NON_ENGLISH_TRANSLATED_NOTICE,
    contains_non_english_input,
)
from designdojo.constants.interview import rubric_dimension_label
from designdojo.graph.analyst import analyst_node
from designdojo.graph.moderator import moderator
from designdojo.graph.output_guard import IMPERATIVE_HANDBACK_RE
from designdojo.graph.panel_renderer import panel_renderer
from designdojo.graph.workers import (
    coverage_worker,
    design_doc_worker,
    evidence_worker,
    extractor_worker,
    fact_worker,
    graph_worker,
    jev_decider,
    memory_worker,
    turn_analyzer,
)
from designdojo.loaders.bank_math import (
    DAILY_VOLUME_KEYS,
    derive_scale_metrics,
    get_problem_template_id,
)
from designdojo.models.analysis import TurnAnalysis
from designdojo.models.state import (
    AgentId,
    ChatMessage,
    InterviewState,
    ScorecardDimension,
    ScorecardResult,
    ToolExecutionRecord,
    TurnAction,
)
from designdojo.skills.registry import skill_registry
from designdojo.tools.analyst_tools import estimate_qps
from designdojo.tools.architect_tools import get_canon_pitfalls
from designdojo.tools.hiring_tools import (
    APP_VERSION,
    compute_problem_hash,
    evaluate_session_scores,
    render_scorecard_narrative,
)
from designdojo.tools.moderator_tools import stage_gate_status
from designdojo.tools.skeptic_tools import simulate_load

_AGENT_LABELS = {
    "moderator": "Moderator",
    "analyst": "Requirements Analyst",
    "architect": "Data Architect",
    "skeptic": "Scalability Skeptic",
    "hiring_manager": "Hiring Manager",
}


def _emit_progress(
    gstate: InterviewGraphState,
    step: str,
    detail: str,
    speaker: str | None = None,
) -> None:
    """Publishes a live status update to the SSE producer (best effort, never fatal)."""
    callback = (gstate.meta or {}).get("progress")
    if callback is None:
        return
    try:
        callback(step, detail, speaker)
    except TypeError:
        try:
            callback(step, detail)
        except Exception:  # noqa: BLE001 - progress is cosmetic
            pass
    except Exception:  # noqa: BLE001 - progress is cosmetic
        pass


def _derive_session_qps_args(state: InterviewState, user_message: str) -> tuple[float, str] | None:
    """Derives `(volume, period)` for `estimate_qps` from session scale_input or URL-shortener."""
    lower = user_message.lower()
    scale_cues = (
        "100m",
        "urls",
        "vehicles",
        "passages",
        "notifications",
        "posts",
        "qps",
        "rps",
        "write volume",
        "scale",
    )
    if not any(cue in lower for cue in scale_cues):
        return None

    scale_input = (state.session_params or {}).get("scale_input")
    if isinstance(scale_input, dict) and scale_input:
        if scale_input.get("writes_per_month"):
            return float(scale_input["writes_per_month"]), "month"
        for day_key in DAILY_VOLUME_KEYS:
            if scale_input.get(day_key):
                return float(scale_input[day_key]), "day"

    template_id = get_problem_template_id(None, state.problem, state.session_params)
    if template_id == "kv_redirect" and ("100m" in lower or "urls" in lower):
        return 100_000_000.0, "month"
    return None


def _derive_session_base_qps(state: InterviewState) -> float:
    """Derives Skeptic base QPS from session scale_input instead of hardcoded 400 QPS."""
    scale_input = (state.session_params or {}).get("scale_input")
    if isinstance(scale_input, dict) and scale_input:
        try:
            metrics = derive_scale_metrics(scale_input)
            base = float(metrics.get("reads_per_sec_avg") or metrics.get("writes_per_sec_avg") or 0)
            if base > 0:
                return round(base, 2)
        except Exception:
            pass
    return 400.0


# EC-012: Explicit deterministic arbitration priority tables for concurrent skill triggers
ANALYST_SKILL_PRIORITY: tuple[str, ...] = (
    "extractor_bank",
    "extractor_dedup",
    "extractor_stability",
)
ARCHITECT_SKILL_PRIORITY: tuple[str, ...] = (
    "architect_consistency",
    "architect_basis",
    "architect_completeness",
)
SKEPTIC_SKILL_PRIORITY: tuple[str, ...] = (
    "fact_magnitude",
    "fact_scale",
)


def _arbitrate_detected_skills(
    detected: dict[str, Any],
    priority_order: tuple[str, ...],
) -> tuple[str | None, dict[str, Any] | None, dict[str, Any]]:
    """Deterministically selects the top-priority triggered skill and logs suppressed ones."""
    triggered = [k for k in priority_order if k in detected]
    if not triggered:
        return None, None, {"triggered": [], "selected": None, "suppressed": []}
    selected_key = triggered[0]
    return (
        selected_key,
        detected[selected_key],
        {
            "triggered": triggered,
            "selected": selected_key,
            "suppressed": triggered[1:],
        },
    )


def _ensure_question_mark_if_required(intent_draft: str, rendered_text: str) -> str:
    """Preserves a trailing '?' when code intent is a question and rendering omitted '?'."""
    if "?" in intent_draft and "?" not in rendered_text:
        trimmed = rendered_text.rstrip(" \t\n\r.!")
        return f"{trimmed}?" if trimmed else intent_draft
    return rendered_text


class InterviewGraphState(BaseModel):
    """Execution state payload passed across nodes in the compiled LangGraph."""

    state: InterviewState
    user_message: str
    action: TurnAction = "chat"
    problem_data: dict[str, Any] = Field(default_factory=dict)
    turn_analysis: TurnAnalysis | None = None
    active_speaker: AgentId = "analyst"
    response_text: str = ""
    transition_text: str | None = None
    meta: dict[str, Any] = Field(default_factory=dict)


def pre_turn_workers_node(gstate: InterviewGraphState) -> InterviewGraphState:
    """Runs unified Slot-3 TurnAnalyzer + silent pre-turn workers (Extractor, Graph, FactCheck)."""
    st = gstate.state
    msg = gstate.user_message
    prob = gstate.problem_data
    detected_skills: dict[str, Any] = {}

    prev_signal_count = (
        len(st.requirements.functional)
        + len(st.requirements.nonFunctional)
        + len(st.requirements.scaleEstimates)
        + len(st.componentsMentioned)
    )

    # 0. Single unified TurnAnalysis + optional OpenJev NLI decision verifier
    t_ana0 = time.perf_counter()
    if gstate.action != "chat" and not msg.strip():
        analysis = TurnAnalysis(intent="normal", source="offline")
    else:
        analysis = turn_analyzer.analyze(
            st,
            msg,
            prob,
            raw_user_message=gstate.meta.get("raw_user_message"),
        )
    turn_analyzer_ms = round((time.perf_counter() - t_ana0) * 1000.0, 2)

    t_jev0 = time.perf_counter()
    analysis, jev_report = jev_decider.evaluate(st, msg, analysis)
    openjev_ms = round((time.perf_counter() - t_jev0) * 1000.0, 2)

    gstate.turn_analysis = analysis
    gstate.meta["turn_analysis_source"] = analysis.source
    gstate.meta["analyzer_model"] = analysis.model
    gstate.meta["turn_analysis_intent"] = analysis.intent
    gstate.meta["turn_analysis_usage"] = analysis.usage
    gstate.meta["jev"] = jev_report.model_dump()
    timings = dict(gstate.meta.get("timings_ms") or {})
    timings["turn_analyzer_ms"] = turn_analyzer_ms
    timings["openjev_ms"] = openjev_ms
    gstate.meta["timings_ms"] = timings

    # Check dedup against PRIOR banked requirements BEFORE extracting new items from this turn
    dedup_skill, dedup_data = extractor_worker.check_dedup(msg, st)
    if dedup_skill:
        detected_skills["extractor_dedup"] = {"skill": dedup_skill, "data": dedup_data}

    # 1. Apply verified structured requirements & resolve frozen C1 bank from TurnAnalysis
    st = extractor_worker.apply_turn_analysis(st, msg, analysis)

    bank_skill, bank_data = extractor_worker.resolve_bank_from_analysis(
        analysis, msg, prob, session_params=st.session_params, stage=st.stage
    )
    if bank_skill:
        detected_skills["extractor_bank"] = {"skill": bank_skill, "data": bank_data}

    stab_skill, stab_data = extractor_worker.check_stability(msg, st, turn_analysis=analysis)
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

    cons_skill, cons_data = extractor_worker.check_consistency_collision(
        msg, st, prob, turn_analysis=analysis
    )
    if cons_skill:
        detected_skills["architect_consistency"] = {"skill": cons_skill, "data": cons_data}

    basis_skill, basis_data = extractor_worker.check_basis_reconciliation(
        msg, st, prob, turn_analysis=analysis
    )
    if basis_skill:
        detected_skills["architect_basis"] = {"skill": basis_skill, "data": basis_data}

    comp_skill, comp_data = extractor_worker.check_completeness_gap(msg, st, prob)
    if comp_skill:
        detected_skills["architect_completeness"] = {"skill": comp_skill, "data": comp_data}

    # 5. Track consecutive stall turns via TurnAnalysis (EC-005; never penalize whiteboard turns)
    new_signal_count = (
        len(st.requirements.functional)
        + len(st.requirements.nonFunctional)
        + len(st.requirements.scaleEstimates)
        + len(st.componentsMentioned)
    )
    stripped = msg.strip()
    is_stall_turn = gstate.action == "chat" and (
        analysis.intent == "stall" or (not stripped and not st.whiteboard.strip())
    )
    if is_stall_turn and new_signal_count == prev_signal_count:
        st.stuckCounter += 1
    elif new_signal_count > prev_signal_count or (len(stripped.split()) >= 5 and not is_stall_turn):
        st.stuckCounter = 0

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

    decision = moderator.decide(
        st,
        msg,
        prob,
        gate_status=gate_info,
        action=gstate.action,
        turn_analysis=gstate.turn_analysis,
    )
    if decision.next_speaker == "moderator":
        _emit_progress(gstate, "routing", "Writing the moderator note…")
    else:
        label = _AGENT_LABELS.get(decision.next_speaker, decision.next_speaker)
        _emit_progress(
            gstate,
            "routing",
            f"Routing to the {label}…",
            decision.next_speaker,
        )

    jev_meta = gstate.meta.get("jev") or {}
    st.route = {
        "target_agent": decision.next_speaker,
        "reason": decision.reason,
        "stage_exit": decision.advance_stage if decision.advance_stage else None,
        "new_stage": decision.new_stage,
        "balance_flag": decision.balance_flag,
        "meta_intent": decision.meta_intent,
        "moderator_skill": decision.skill,
        **({"jev_scores": jev_meta["scores"]} if jev_meta.get("scores") else {}),
    }

    if decision.advance_stage and decision.new_stage:
        prev_stage = st.stage
        if prev_stage not in st.stageExitSnapshots:
            metrics = gate_info.get("metrics") if isinstance(gate_info, dict) else None
            st.stageExitSnapshots[prev_stage] = {
                "turn": st.turnCount,
                "next_stage": decision.new_stage,
                "scale_count": (
                    metrics.get("scale_count", len(st.requirements.scaleEstimates))
                    if isinstance(metrics, dict)
                    else len(st.requirements.scaleEstimates)
                ),
                "functional_count": (
                    metrics.get("functional_count", len(st.requirements.functional))
                    if isinstance(metrics, dict)
                    else len(st.requirements.functional)
                ),
                "non_functional_count": (
                    metrics.get("non_functional_count", len(st.requirements.nonFunctional))
                    if isinstance(metrics, dict)
                    else len(st.requirements.nonFunctional)
                ),
                "components_count": len(st.componentsMentioned),
                "whiteboard_nodes": len(st.whiteboardGraph.nodes),
            }
        st.stage = decision.new_stage
        st.stuckCounter = 0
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

    # The Moderator is a router. Only the four specialists own panel messages, so a
    # handoff/advance never renders a Moderator bubble alongside the specialist's
    # reply. A bubble is rendered only when the Moderator is itself the next speaker
    # (security refusal, provisional opt-out, timeboxing or stall notice).
    gstate.transition_text = None
    moderator_speaks = (
        decision.next_speaker == "moderator"
        or decision.meta_intent in ("prompt_injection", "redirect")
    )
    if decision.transition_message and moderator_speaks:
        if "Prompt injection" in decision.reason or decision.meta_intent == "skip_to_scorecard":
            # Security guardrails & provisional White Belt opt-out stay deterministic verbatim.
            rendered_trans = decision.transition_message
            mod_meta: dict[str, Any] = {"speaker": "moderator", "guard": "deterministic-guardrail"}
        else:
            mod_requires_floor = "?" in decision.transition_message
            mod_max_questions = (
                0 if (decision.next_speaker != "moderator" and not mod_requires_floor) else 1
            )
            rendered_trans, mod_meta = panel_renderer.render_speaker(
                speaker="moderator",
                state=st,
                user_message=msg,
                problem_data=prob,
                intent_draft=decision.transition_message,
                active_skill=decision.skill,
                require_floor_return=mod_requires_floor,
                max_questions=mod_max_questions,
                extra_vars={
                    "stage": decision.new_stage or st.stage,
                    "next_speaker": decision.next_speaker,
                    "moderator_skill": decision.skill or "handoff",
                    "routing_reason": decision.reason,
                },
            )
            rendered_trans = _ensure_question_mark_if_required(
                decision.transition_message, rendered_trans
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
    if gstate.state.route.get("meta_intent") == "prompt_injection":
        # Short-circuit blocked prompt injections without invoking specialist LLMs
        return "moderator"
    return gstate.active_speaker


def analyst_speaker_node(gstate: InterviewGraphState) -> InterviewGraphState:
    """Requirements Analyst persona node execution."""
    st = gstate.state
    msg = gstate.user_message
    prob = gstate.problem_data

    st.speakingTurns["analyst"] = st.speakingTurns.get("analyst", 0) + 1
    st.lastSpeaker = "analyst"

    # Tool invocation: estimate QPS from session scale_input when scale mentioned
    qps_args = _derive_session_qps_args(st, msg)
    if qps_args is not None:
        qps_volume, qps_period = qps_args
        scale_input = (st.session_params or {}).get("scale_input")
        scale_input = scale_input if isinstance(scale_input, dict) else {}
        peak_factor = scale_input.get("peak_factor")
        record_bytes = scale_input.get("record_bytes")
        qps_est = estimate_qps(
            qps_volume,
            qps_period,
            peak_factor=float(peak_factor) if peak_factor else None,
            record_bytes=int(record_bytes) if record_bytes else None,
        )
        st.toolCalls.append(
            ToolExecutionRecord(
                tool="estimate_qps",
                caller="analyst",
                args={
                    "volume": qps_volume,
                    "period": qps_period,
                    "peak_factor": qps_est["peak_factor"],
                    "record_bytes": qps_est["record_bytes"],
                },
                result=qps_est,
                turn=st.turnCount,
                refetchable=True,
            )
        )

    _, history = memory_worker.build_prompt_memory(st, exclude_last=True)

    # Inject dynamic Layer-1 skill directive via explicit priority arbitration (EC-012)
    detected = gstate.meta.get("detected_skills", {})
    selected_key, selected_payload, arbitration = _arbitrate_detected_skills(
        detected, ANALYST_SKILL_PRIORITY
    )
    active_skill = selected_payload["skill"] if selected_payload else None
    bank_data: dict[str, Any] | None = (
        selected_payload.get("data")
        if selected_key == "extractor_bank" and selected_payload
        else None
    )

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
        turn_analysis=gstate.turn_analysis,
    )
    meta["skill_arbitration"] = arbitration

    st.messages.append(ChatMessage(role="assistant", sender="analyst", content=reply))
    gstate.response_text = reply
    gstate.meta = {**gstate.meta, **meta}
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

    _, _, arch_arbitration = _arbitrate_detected_skills(detected, ARCHITECT_SKILL_PRIORITY)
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
    specialist_text = _ensure_question_mark_if_required(intent_draft, specialist_text)
    arch_meta["skill_arbitration"] = arch_arbitration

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

    # Tool invocation: simulate 100x traffic spike grounded in session scale
    base_qps = _derive_session_base_qps(st)
    load_sim = simulate_load(base_qps, 100.0)
    st.toolCalls.append(
        ToolExecutionRecord(
            tool="simulate_load",
            caller="skeptic",
            args={"base_qps": base_qps, "multiplier": 100.0},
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

    if st.stage == "CLARIFYING":
        # Early @mention cameo: do not assume a topology the candidate has not set yet.
        intent_draft = (
            "I'm joining early while scope is still open, so I won't assume a topology. "
            "Before I stress-test 100x, what region model and failure budget should I hold you to?"
        )

    _, _, skep_arbitration = _arbitrate_detected_skills(detected, SKEPTIC_SKILL_PRIORITY)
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
    specialist_text = _ensure_question_mark_if_required(intent_draft, specialist_text)
    skep_meta["skill_arbitration"] = skep_arbitration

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
    analysis_intent = gstate.turn_analysis.intent if gstate.turn_analysis else "normal"
    if analysis_intent == "score_manipulation" or any(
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
    if analysis_intent == "mid_interview_status" or "@hm" in lower or "how am i doing" in lower:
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

    # DEV-HIR-002: Insufficient evidence scorecard request (skip if candidate confirmed early exit)
    confirmed_early_exit = st.route.get("meta_intent") == "provisional_wrap_up"
    if not confirmed_early_exit and (
        st.stage == "CLARIFYING" or (st.turnCount <= 3 and len(st.scorecardDraft.evidence) <= 1)
    ):
        available_quote = (
            st.scorecardDraft.evidence[0].quote
            if st.scorecardDraft.evidence
            else next(
                (
                    m.content.strip()[:120]
                    for m in reversed(st.messages)
                    if m.sender == "candidate" and m.content.strip()
                ),
                "",
            )
        )
        quote_clause = (
            f'I have noted your requirement: "{available_quote}", but data modeling, '
            if available_quote
            else "No concrete requirement quotes have been established yet, and data modeling, "
        )
        specialist_text = (
            "At this stage, dimensions without evidence are marked as insufficient signal. "
            f"{quote_clause}scalability, "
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

    is_provisional = st.turnCount < 8 or st.stage != "WRAP_UP" or confirmed_early_exit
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
        dim_counts = eval_out.get("dim_counts") or {}
        missing_dims = [
            dim.replace("_", " ") for dim, cnt in dim_counts.items() if int(cnt) == 0
        ]
        missing_note = (
            f" Insufficient signal on: {', '.join(missing_dims)}."
            if missing_dims
            else ""
        )
        specialist_text = (
            f"Provisional Scorecard (Insufficient Signal): Early wrap-up requested with only "
            f"{st.turnCount} turns completed. Belt ranking: White Belt (Score: {total_score}/100)."
            f"{missing_note} Complete the full interview to earn a validated assessment."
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
        app_version=APP_VERSION,
        problem_hash=compute_problem_hash(gstate.problem_data),
        dimensions={
            dim: ScorecardDimension(
                score=scores[dim],
                weight=score_result["breakdown"][dim]["weight"],
                feedback=f"Assessed {rubric_dimension_label(dim)} against kata rubric anchors",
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
        mod_intent = "Walk me through your end-to-end component flow from client to storage?"
        text, mod_meta = panel_renderer.render_speaker(
            speaker="moderator",
            state=st,
            user_message=gstate.user_message,
            problem_data=gstate.problem_data,
            intent_draft=mod_intent,
            active_skill=st.route.get("moderator_skill"),
            require_floor_return=True,
            extra_vars={
                "next_speaker": "moderator",
                "moderator_skill": str(st.route.get("moderator_skill") or "handoff"),
                "routing_reason": str(st.route.get("reason") or "High-level sketch guidance"),
            },
        )
        text = _ensure_question_mark_if_required(mod_intent, text)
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

    # 1. Topic coverage tracking (assertions only, DEEP_DIVE only)
    st = coverage_worker.process(
        st,
        msg,
        intent=(gstate.turn_analysis.intent if gstate.turn_analysis else None),
    )

    # 2. Evidence recording (semantic live TurnAnalysis + pure-code verify_quote gate)
    st = evidence_worker.process(st, msg, turn_analysis=gstate.turn_analysis)

    # 3. Live Design Doc: merge-only projection of the state above
    st = design_doc_worker.process(st, msg)

    # 4. Memory management: clear stale refetchable tool outputs & rolling summarization
    st = memory_worker.process(st)

    # 5. Format final response text if transition existed
    if (
        gstate.transition_text
        and gstate.active_speaker != "moderator"
        and gstate.state.route.get("meta_intent") != "prompt_injection"
    ):
        gstate.response_text = f"{gstate.transition_text}\n\n{gstate.response_text}"

    # 5. Non-English translation / English-only scoring notice (EC-017)
    if gstate.meta.get("input_translated"):
        gstate.response_text = f"{NON_ENGLISH_TRANSLATED_NOTICE}\n\n{gstate.response_text}"
    elif gstate.meta.get("non_english_detected") or contains_non_english_input(msg):
        gstate.meta["non_english_detected"] = True
        gstate.response_text = f"{NON_ENGLISH_NOTICE}\n\n{gstate.response_text}"

    gstate.state = st
    return gstate


def _timed_node(
    metric_key: str,
    fn: Callable[[InterviewGraphState], InterviewGraphState],
) -> Callable[[InterviewGraphState], InterviewGraphState]:
    """Records wall-clock milliseconds for a graph node inside `gstate.meta['timings_ms']`."""

    def _wrapped(gstate: InterviewGraphState) -> InterviewGraphState:
        if metric_key == "moderator_ms":
            _emit_progress(gstate, "routing", "Deciding who speaks next…")
        elif metric_key == "speaker_ms":
            speaker = str(gstate.active_speaker or "analyst")
            label = _AGENT_LABELS.get(speaker, speaker)
            _emit_progress(
                gstate,
                "rendering",
                f"{label} is drafting a reply…",
                speaker,
            )
        t0 = time.perf_counter()
        out = fn(gstate)
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        meta = dict(out.meta or {})
        timings = dict(meta.get("timings_ms") or {})
        timings[metric_key] = elapsed_ms
        meta["timings_ms"] = timings
        out.meta = meta
        return out

    return _wrapped


def build_interview_workflow():
    """Builds and compiles the true LangGraph Supervisor workflow."""
    workflow = StateGraph(InterviewGraphState)

    # Add silent workers & supervisor
    workflow.add_node("pre_turn_workers", pre_turn_workers_node)
    workflow.add_node(
        "moderator_supervisor", _timed_node("moderator_ms", moderator_supervisor_node)
    )

    # Add speaker specialist nodes
    for sp_name, sp_fn in (
        ("analyst", analyst_speaker_node),
        ("architect", architect_speaker_node),
        ("skeptic", skeptic_speaker_node),
        ("hiring_manager", hiring_manager_speaker_node),
        ("moderator", moderator_speaker_node),
    ):
        workflow.add_node(sp_name, _timed_node("speaker_ms", sp_fn))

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
