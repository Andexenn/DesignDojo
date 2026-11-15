from __future__ import annotations

from app.graph.workers.coverage_tracker import CoverageTrackerWorker
from app.graph.workers.evidence_recorder import EvidenceRecorderWorker
from app.graph.workers.extractor import RequirementsExtractorWorker
from app.graph.workers.fact_checker import FactCheckerWorker
from app.graph.workers.graph_builder import GraphBuilderWorker

extractor_worker = RequirementsExtractorWorker()
evidence_worker = EvidenceRecorderWorker()
coverage_worker = CoverageTrackerWorker()
graph_worker = GraphBuilderWorker()
fact_worker = FactCheckerWorker()

__all__ = [
    "CoverageTrackerWorker",
    "EvidenceRecorderWorker",
    "FactCheckerWorker",
    "GraphBuilderWorker",
    "RequirementsExtractorWorker",
    "coverage_worker",
    "evidence_worker",
    "extractor_worker",
    "fact_worker",
    "graph_worker",
]
