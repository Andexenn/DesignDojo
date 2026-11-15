from __future__ import annotations

import re

from designdojo.models.state import GraphEdge, GraphNode, InterviewState, WhiteboardGraph

COMPONENT_CATEGORIES = {
    "client": ("client", "browser", "mobile", "app", "user"),
    "lb": ("load balancer", "lb", "nginx", "envoy", "gateway", "api gateway"),
    "cache": ("redis", "memcached", "cache", "cdn", "cloudfront"),
    "database": (
        "postgres",
        "mysql",
        "dynamodb",
        "cassandra",
        "mongodb",
        "database",
        "db",
        "sql",
        "kv store",
    ),
    "queue": ("kafka", "rabbitmq", "sqs", "event stream", "pubsub"),
    "service": ("api service", "service", "shortener service", "worker", "key generation", "auth"),
}


class GraphBuilderWorker:
    """Silent worker node that builds structured graph nodes and edges for React Flow."""

    def process(self, state: InterviewState, user_message: str) -> InterviewState:
        text_to_parse = f"{state.whiteboard} {user_message}"
        if not text_to_parse.strip():
            return state

        # 1. Parse whiteboard syntax: "A -> B -> C"
        if "->" in state.whiteboard:
            self._parse_arrow_syntax(state.whiteboard, state)

        # 2. Extract mentioned components into state.componentsMentioned and nodes
        self._extract_components(text_to_parse, state)

        return state

    def _parse_arrow_syntax(self, whiteboard_text: str, state: InterviewState) -> None:
        parts = [p.strip() for p in whiteboard_text.split("->") if p.strip()]
        if len(parts) < 2:
            return

        existing_node_ids = {n.id for n in state.whiteboardGraph.nodes}
        nodes: list[GraphNode] = list(state.whiteboardGraph.nodes)
        edges: list[GraphEdge] = list(state.whiteboardGraph.edges)

        for i, part in enumerate(parts):
            node_id = re.sub(r"[^a-zA-Z0-9_]", "_", part.lower())
            if node_id not in existing_node_ids:
                category = self._classify_category(part)
                nodes.append(GraphNode(id=node_id, label=part, category=category))
                existing_node_ids.add(node_id)

            if i > 0:
                prev_id = re.sub(r"[^a-zA-Z0-9_]", "_", parts[i - 1].lower())
                edge_exists = any(e.source == prev_id and e.target == node_id for e in edges)
                if not edge_exists:
                    edges.append(GraphEdge(source=prev_id, target=node_id))

        state.whiteboardGraph = WhiteboardGraph(nodes=nodes, edges=edges)

    def _extract_components(self, text: str, state: InterviewState) -> None:
        lower = text.lower()
        known_components = [
            "Load Balancer",
            "API Gateway",
            "Redis",
            "Postgres",
            "MySQL",
            "Cassandra",
            "DynamoDB",
            "Kafka",
            "S3",
            "Key Generation Service",
            "Rate Limiter",
        ]
        for comp in known_components:
            if comp.lower() in lower and comp not in state.componentsMentioned:
                state.componentsMentioned.append(comp)

    def _classify_category(self, label: str) -> str:
        lower = label.lower()
        for cat, keywords in COMPONENT_CATEGORIES.items():
            if any(kw in lower for kw in keywords):
                return cat
        return "service"
