"""Kata pool coverage gate for the #92 six-tuple expansion."""

from __future__ import annotations

from designdojo.loaders.problem_loader import ProblemLoader
from designdojo.loaders.session_sampler import session_sampler

NEW_TUPLES = {
    "feed_pull_merge_green",
    "feed_cold_cache_blue",
    "url_multi_tenant_yellow",
    "toll_ledger_blue",
    "notif_preference_green",
    "notif_single_channel_white",
}


def test_kata_pool_reaches_twenty_distinct_tuples() -> None:
    """#92: the hand-authored pool is 20 distinct tuples and white spans two briefs."""
    tuple_ids: list[str] = []
    for pid in ProblemLoader.list_problems():
        problem = ProblemLoader.load_problem(pid)
        tuple_ids.extend(
            t["tuple_id"] for t in problem["structural_metadata"]["parameter_tuples"]
        )

    assert len(tuple_ids) == 20
    assert len(set(tuple_ids)) == 20
    assert NEW_TUPLES <= set(tuple_ids)

    white = session_sampler.sample_session(
        problem_id="notification-service", target_belt="white"
    )
    assert white.target_belt == "white"
    assert white.params["tuple_id"] == "notif_single_channel_white"
