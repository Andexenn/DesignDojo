from __future__ import annotations

from designdojo.graph.workers.coverage_tracker import CoverageTrackerWorker
from designdojo.graph.workers.evidence_recorder import EvidenceRecorderWorker
from designdojo.graph.workers.extractor import RequirementsExtractorWorker
from designdojo.graph.workers.fact_checker import FactCheckerWorker
from designdojo.graph.workers.graph_builder import GraphBuilderWorker
from designdojo.graph.workers.memory_compactor import MemoryCompactorWorker, memory_worker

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
    "MemoryCompactorWorker",
    "RequirementsExtractorWorker",
    "coverage_worker",
    "evidence_worker",
    "extractor_worker",
    "fact_worker",
    "graph_worker",
    "memory_worker",
]
