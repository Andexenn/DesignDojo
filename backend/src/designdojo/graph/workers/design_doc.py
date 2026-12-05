"""Builds the Live Design Doc from state the engine already tracks (issue #31).

The worker never invents values. It copies requirements and capacity estimates,
extracts only explicit HTTP method/path pairs from candidate messages, reads
storage entities from the whiteboard graph, and records covered topics as settled
trade-offs. Merge is monotonic: once a section is established it never regresses.
"""

from __future__ import annotations

import re

from designdojo.models.state import (
    DesignDocApi,
    DesignDocEntity,
    DesignDocItem,
    DesignDocTradeoff,
    InterviewState,
)

_HTTP_RE = re.compile(
    r"\b(GET|POST|PUT|PATCH|DELETE)\s+(/[A-Za-z0-9_\-/{}.<>:]+)",
    re.IGNORECASE,
)
_STORAGE_CATEGORIES = {"database", "cache", "storage"}


def _normalize(text: str) -> str:
    return " ".join(text.lower().split())


def _purpose_for(content: str, match_text: str) -> str:
    for line in content.splitlines():
        if match_text.lower() in line.lower():
            return line.strip()[:160]
    return content.strip()[:160]


class DesignDocWorker:
    """Deterministically folds engine state into a merge-only design document."""

    def _merge_items(
        self,
        existing: list[DesignDocItem],
        incoming: list[str],
        turn: int,
    ) -> list[DesignDocItem]:
        merged = list(existing)
        seen = {_normalize(item.text) for item in merged}
        for text in incoming:
            clean = str(text or "").strip()
            key = _normalize(clean)
            if not key or key in seen:
                continue
            merged.append(DesignDocItem(text=clean, turn=turn))
            seen.add(key)
        return merged

    def process(self, state: InterviewState, user_message: str = "") -> InterviewState:
        doc = state.designDoc.model_copy(deep=True)
        turn = state.turnCount

        doc.functional = self._merge_items(
            doc.functional, state.requirements.functional, turn
        )
        doc.non_functional = self._merge_items(
            doc.non_functional, state.requirements.nonFunctional, turn
        )

        capacity = list(state.requirements.scaleEstimates)
        for record in state.toolCalls:
            if record.tool != "estimate_qps":
                continue
            result = record.result if isinstance(record.result, dict) else {}
            summary = str(result.get("summary") or "").strip()
            if summary:
                capacity.append(summary)
        doc.capacity = self._merge_items(doc.capacity, capacity, turn)

        # APIs: only explicit method + path pairs written by the candidate.
        apis = list(doc.apis)
        seen_apis = {(api.method.upper(), api.path) for api in apis}
        for message in state.messages:
            if message.role != "user":
                continue
            for match in _HTTP_RE.finditer(message.content or ""):
                key = (match.group(1).upper(), match.group(2))
                if key in seen_apis:
                    continue
                apis.append(
                    DesignDocApi(
                        method=key[0],
                        path=key[1],
                        purpose=_purpose_for(message.content, match.group(0)),
                        turn=turn,
                    )
                )
                seen_apis.add(key)
        doc.apis = apis

        # Data model: storage nodes already on the whiteboard, with their edges.
        entities: dict[str, DesignDocEntity] = {
            entity.name: entity for entity in doc.data_model
        }
        nodes = {node.id: node for node in state.whiteboardGraph.nodes}
        for node in nodes.values():
            if node.category.lower() not in _STORAGE_CATEGORIES:
                continue
            relationships: list[str] = []
            for edge in state.whiteboardGraph.edges:
                source = nodes.get(edge.source)
                target = nodes.get(edge.target)
                if source is None or target is None:
                    continue
                if edge.source == node.id or edge.target == node.id:
                    relationships.append(f"{source.label} → {target.label}")
            existing = entities.get(node.label)
            if existing is None:
                entities[node.label] = DesignDocEntity(
                    name=node.label,
                    relationships=relationships,
                    turn=turn,
                )
            else:
                merged_relationships = list(existing.relationships)
                for relationship in relationships:
                    if relationship not in merged_relationships:
                        merged_relationships.append(relationship)
                existing.relationships = merged_relationships
        doc.data_model = list(entities.values())

        # Settled trade-offs: covered topics plus the candidate's verified quote.
        tradeoffs = list(doc.tradeoffs)
        seen_topics = {item.topic for item in tradeoffs}
        covered = sorted(
            (item for item in state.coverage.values() if item.covered),
            key=lambda item: item.turn_covered or 0,
        )
        for item in covered:
            if item.topic in seen_topics:
                continue
            tradeoffs.append(
                DesignDocTradeoff(
                    topic=item.topic,
                    decision=item.evidence_quote,
                    turn=item.turn_covered or turn,
                )
            )
            seen_topics.add(item.topic)
        doc.tradeoffs = tradeoffs

        doc.updated_at_turn = turn
        state.designDoc = doc
        return state
