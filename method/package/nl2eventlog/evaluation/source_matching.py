"""Offline occurrence-level event-log scoring with frozen activity judgments."""

from dataclasses import dataclass
from typing import Hashable


@dataclass(frozen=True)
class Source:
    """Verified physical source locator, with an optional within-record discriminator."""

    table: str
    record: tuple[tuple[str, Hashable], ...]
    column: str
    occurrence: str | tuple[tuple[str, Hashable], ...] = ""


@dataclass(frozen=True)
class Event:
    """One occurrence, retaining the original activity and verified source if available."""

    case: Hashable
    activity: str
    timestamp: str
    source: Source | None = None
    provenance_issue: str = ""


def metrics(tp, predicted, gold):
    """PURPOSE: Compute occurrence metrics. INPUT: Counts with multiplicity. OUTPUT: P/R/F1 and exact."""
    return {
        "true_positive": tp, "predicted_events": predicted, "gold_events": gold,
        "false_positive": predicted - tp, "false_negative": gold - tp,
        "precision": tp / predicted if predicted else float(gold == 0),
        "recall": tp / gold if gold else float(predicted == 0),
        "f1": 2 * tp / (predicted + gold) if predicted + gold else 1.0,
        "exact_match": tp == predicted == gold,
    }


def source_key(event):
    """PURPOSE: Require all five identity fields for recovery. INPUT: Event. OUTPUT: Case, verified source and time key."""
    return (event.case, event.source, event.timestamp) if event.case is not None and event.source and event.timestamp else None
