"""Service managing local SQLite observability traces and performance spans."""

from __future__ import annotations

from typing import Any

from fastapi import HTTPException

from designdojo.observability.store import LocalTraceStore
from designdojo.schemas.observability import TraceClearResponse, TraceListResponse


class TraceService:
    """Encapsulates local trace queries, span inspections, and deletion."""

    def __init__(self, trace_store: LocalTraceStore) -> None:
        self.trace_store = trace_store

    def list_traces(
        self,
        session_id: str | None = None,
        status: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> TraceListResponse:
        """Returns summarized trace items with total count."""
        traces = self.trace_store.list_traces(
            session_id=session_id,
            status=status,
            limit=limit,
            offset=offset,
        )
        return TraceListResponse(traces=traces, count=len(traces))

    def get_trace_stats(self) -> dict[str, Any]:
        """Returns aggregated token usage, duration, and error metrics."""
        return self.trace_store.get_stats()

    def get_trace(self, trace_id: str) -> dict[str, Any]:
        """Retrieves a single trace with all child spans and attributes."""
        trace = self.trace_store.get_trace(trace_id)
        if not trace:
            raise HTTPException(status_code=404, detail=f"Trace '{trace_id}' not found.")
        return trace.model_dump()

    def clear_traces(self, session_id: str | None = None) -> TraceClearResponse:
        """Purges execution traces from SQLite."""
        deleted = self.trace_store.clear_traces(session_id=session_id)
        return TraceClearResponse(status="cleared", deleted_count=deleted)
