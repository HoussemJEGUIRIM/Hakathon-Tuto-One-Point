"""Aggregation: deduplication, static/LLM merging, grouping and severity policy."""

from auditor.aggregate.aggregator import AggregatedFindings, FindingAggregator
from auditor.aggregate.consumer import FindingsConsumer
from auditor.aggregate.severity import SeverityPolicy

__all__ = ["AggregatedFindings", "FindingAggregator", "FindingsConsumer", "SeverityPolicy"]
