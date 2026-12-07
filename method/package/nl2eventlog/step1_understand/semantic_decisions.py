"""Scope-bound Step 1 semantic decisions carried by existing native records."""

from nl2eventlog.common.graph_identifiers import content_hash


def semantic_status(states):
    """PURPOSE: Separate semantic conflict, counterevidence and absence of support.
    INPUT: Existing native status names. OUTPUT: Supported, conflict, unsupported or unknown.
    """
    values = set(states)
    if values & {"conflict", "conflicting", "ambiguous"}:
        return "conflict"
    if values & {"unsupported", "excluded", "rejected", "non_occurrence", "incompatible"}:
        return "unsupported"
    return "supported" if values == {"supported"} else "unknown"


def decision_record(candidate_id, target, decision, evidence, scope, *, status, reason):
    """PURPOSE: Make one existing judgment reusable within its exact candidate, question and scope.
    INPUT: Stable candidate ID, semantic target, conclusion, scoped evidence IDs and reason.
    OUTPUT: Version-independent receipt keyed by input identity, not by its conclusion.
    """
    return {
        "id": "judgment:" + content_hash([candidate_id, target, scope]),
        "candidate_id": candidate_id, "target": target, "decision": decision,
        "evidence_ids": sorted({item for item in evidence if item}), "scope": scope,
        "status": status, "reason": reason,
    }


def review_trigger(receipt, *, dependency_missing=False):
    """PURPOSE: Route an unresolved meaning once without treating a missing result as rejection.
    INPUT: Optional native judgment and whether a newly required dependency is missing.
    OUTPUT: Trigger category, or None for an already resolved, decisively unsupported or attempted judgment.
    """
    if dependency_missing:
        return "cross_component_dependency"
    if not receipt:
        return "missing_decision"
    if receipt.get("review_attempted") or receipt["status"] == "unsupported":
        return None
    if receipt["status"] == "conflict":
        return "conflicting_evidence"
    if receipt["status"] == "unknown" or not receipt.get("evidence_ids"):
        return "insufficient_evidence"
    return None
