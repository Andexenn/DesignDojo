from __future__ import annotations

from designdojo.graph.workers.coverage_tracker import CoverageTrackerWorker
from designdojo.graph.workers.evidence_recorder import EvidenceRecorderWorker
from designdojo.graph.workers.extractor import RequirementsExtractorWorker, extractor_worker
from designdojo.graph.workers.fact_checker import FactCheckerWorker
from designdojo.graph.workers.graph_builder import GraphBuilderWorker
from designdojo.graph.workers.jev_decider import OpenJevDecisionWorker, jev_decider
from designdojo.graph.workers.memory_compactor import MemoryCompactorWorker, memory_worker
from designdojo.graph.workers.offline_analyzer import analyze_turn_offline
from designdojo.graph.workers.translator import InputTranslatorWorker, translator_worker
from designdojo.graph.workers.turn_analyzer import TurnAnalyzerWorker, turn_analyzer

evidence_worker = EvidenceRecorderWorker()
coverage_worker = CoverageTrackerWorker()
graph_worker = GraphBuilderWorker()
fact_worker = FactCheckerWorker()

__all__ = [
    "CoverageTrackerWorker",
    "EvidenceRecorderWorker",
    "FactCheckerWorker",
    "GraphBuilderWorker",
    "InputTranslatorWorker",
    "MemoryCompactorWorker",
    "OpenJevDecisionWorker",
    "RequirementsExtractorWorker",
    "TurnAnalyzerWorker",
    "analyze_turn_offline",
    "coverage_worker",
    "evidence_worker",
    "extractor_worker",
    "fact_worker",
    "graph_worker",
    "jev_decider",
    "memory_worker",
    "translator_worker",
    "turn_analyzer",
]
