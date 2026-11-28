from __future__ import annotations

import re

from designdojo.constants.architecture import COMPONENT_CATEGORIES, KNOWN_WHITEBOARD_COMPONENTS
from designdojo.models.state import GraphEdge, GraphNode, InterviewState, WhiteboardGraph

ARROW_NORMALIZE_RE = re.compile(r"\s*(?:-+>|=>)\s*")


class GraphBuilderWorker:
    """Silent worker node that builds structured graph nodes and edges for React Flow."""

    def process(self, state: InterviewState, user_message: str) -> InterviewState:
        text_to_parse = f"{state.whiteboard} {user_message}"
        if not text_to_parse.strip():
            return state

        # 1. Parse arrow topology line-by-line ("A -> B -> C") from whiteboard and chat
        if ARROW_NORMALIZE_RE.search(state.whiteboard):
            self._parse_arrow_syntax(state.whiteboard, state, from_chat=False)
        if ARROW_NORMALIZE_RE.search(user_message):
            self._parse_arrow_syntax(user_message, state, from_chat=True)

        # 2. Extract mentioned components into state.componentsMentioned
        self._extract_components(text_to_parse, state)

        return state

    @staticmethod
    def _slugify_node(label: str) -> str:
        return re.sub(r"[^a-zA-Z0-9_]", "_", label.lower()).strip("_") or "node"

    @staticmethod
    def _clean_arrow_part(raw_part: str, *, is_first: bool, from_chat: bool) -> str | None:
        part = raw_part.strip()
        if is_first and ":" in part:
            after_colon = part.rsplit(":", 1)[-1].strip()
            if after_colon:
                part = after_colon
        part = part.strip(" \t\r\n.,;!?")
        if not part:
            return None
        if from_chat and (len(part) > 50 or len(part.split()) > 6):
            return None
        return part

    def _parse_arrow_syntax(
        self,
        source_text: str,
        state: InterviewState,
        *,
        from_chat: bool = False,
    ) -> None:
        existing_node_ids = {n.id for n in state.whiteboardGraph.nodes}
        nodes: list[GraphNode] = list(state.whiteboardGraph.nodes)
        edges: list[GraphEdge] = list(state.whiteboardGraph.edges)

        for raw_line in source_text.splitlines():
            if not ARROW_NORMALIZE_RE.search(raw_line):
                continue
            normalized = ARROW_NORMALIZE_RE.sub(" -> ", raw_line)
            raw_parts = [p.strip() for p in normalized.split("->") if p.strip()]
            cleaned_parts: list[str] = []
            for idx, raw_part in enumerate(raw_parts):
                cleaned = self._clean_arrow_part(
                    raw_part,
                    is_first=(idx == 0),
                    from_chat=from_chat,
                )
                if cleaned is None:
                    cleaned_parts = []
                    break
                cleaned_parts.append(cleaned)
            if len(cleaned_parts) < 2:
                continue

            for i, part in enumerate(cleaned_parts):
                node_id = self._slugify_node(part)
                if node_id not in existing_node_ids:
                    category = self._classify_category(part)
                    nodes.append(GraphNode(id=node_id, label=part, category=category))
                    existing_node_ids.add(node_id)

                if i > 0:
                    prev_id = self._slugify_node(cleaned_parts[i - 1])
                    if not any(e.source == prev_id and e.target == node_id for e in edges):
                        edges.append(GraphEdge(source=prev_id, target=node_id))

        state.whiteboardGraph = WhiteboardGraph(nodes=nodes, edges=edges)

    def _extract_components(self, text: str, state: InterviewState) -> None:
        lower = text.lower()
        for comp in KNOWN_WHITEBOARD_COMPONENTS:
            pattern = rf"\b{re.escape(comp.lower())}\b"
            if re.search(pattern, lower) and comp not in state.componentsMentioned:
                state.componentsMentioned.append(comp)

    def _classify_category(self, label: str) -> str:
        lower = label.lower()
        for cat, keywords in COMPONENT_CATEGORIES.items():
            if any(kw in lower for kw in keywords):
                return cat
        return "service"
