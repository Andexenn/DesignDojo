"""One scale source: session tuple peak/record must drive every derived figure."""

from __future__ import annotations

import json
from pathlib import Path

from designdojo.loaders.bank_math import derive_scale_metrics
from designdojo.loaders.problem_loader import ProblemLoader
from designdojo.tools.analyst_tools import estimate_qps


def _toll_black_scale() -> dict:
    problem = ProblemLoader.load_problem("vietnam-toll-network")
    tuples = problem["structural_metadata"]["parameter_tuples"]
    black = next(item for item in tuples if item["tuple_id"] == "toll_tet_black")
    return black["scale_input"]


def test_estimate_qps_uses_the_session_peak_and_record_size() -> None:
    res = estimate_qps(
        10_000_000,
        "day",
        peak_factor=10.0,
        record_bytes=200,
    )

    assert 115.5 <= res["avg_qps"] <= 115.9
    assert 1155 <= res["peak_qps"] <= 1160  # 10x Tet, not the 2.5x default
    assert 729 <= res["estimated_annual_storage_gb"] <= 731


def test_estimate_qps_matches_the_tuple_derivation() -> None:
    scale = _toll_black_scale()
    res = estimate_qps(
        float(scale["vehicles_per_day"]),
        "day",
        peak_factor=float(scale["peak_factor"]),
        record_bytes=int(scale["record_bytes"]),
    )
    derived = derive_scale_metrics(scale)

    assert res["avg_qps"] == round(derived["writes_per_sec_avg"], 2)
    assert res["peak_qps"] == round(derived["writes_per_sec_peak"], 2)
    assert res["estimated_annual_storage_gb"] == round(derived["annual_storage_gb"], 2)


def test_no_problem_data_uses_the_ambiguous_200B_wording() -> None:
    roots = [
        Path(__file__).resolve().parents[2] / "data" / "problems",
        Path(__file__).resolve().parents[1] / "src" / "designdojo" / "data" / "problems",
    ]
    offenders: list[str] = []
    for root in roots:
        for path in sorted(root.glob("*.json")):
            if "200B" in path.read_text(encoding="utf-8"):
                offenders.append(str(path))
    assert offenders == []
