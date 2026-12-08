"""Trace retention is enforced at startup and periodically after writes."""

from __future__ import annotations

import designdojo.main as main_module
import designdojo.observability.tracer as tracer
from designdojo.main import create_app
from fastapi.testclient import TestClient


def test_prune_runs_once_per_write_threshold(monkeypatch) -> None:
    calls: list[int] = []

    monkeypatch.setattr(
        tracer.trace_store,
        "prune_old_traces",
        lambda *args, **kwargs: calls.append(1),
    )
    monkeypatch.setattr(tracer, "_writes_since_prune", tracer.PRUNE_EVERY_WRITES - 1)

    tracer._prune_after_write()
    assert calls == [1]
    assert tracer._writes_since_prune == 0

    tracer._prune_after_write()
    assert calls == [1]


def test_startup_prunes_old_traces(monkeypatch) -> None:
    calls: list[int] = []
    monkeypatch.setattr(
        main_module.trace_store,
        "prune_old_traces",
        lambda *args, **kwargs: calls.append(1),
    )

    with TestClient(create_app()):
        pass

    assert calls, "lifespan startup must prune traces"
