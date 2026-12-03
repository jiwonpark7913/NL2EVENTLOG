"""Project frozen EEG metadata for implicit Case selection."""

from collections import defaultdict
import re
from time import perf_counter

from nl2eventlog.common.attribution_policy import attribution_adjacency, documented_reference_roles
from nl2eventlog.common.rank_evidence_documents import rank_documents
from nl2eventlog.eeg.eeg_store import GROUPING
from nl2eventlog.step2_retrieve_and_interpret.serialize_role_payloads import fingerprint

EXPLICIT_CASE = re.compile(
    r"\b(?:group(?:ed|ing)?(?:\s+the\s+(?:event\s+)?log)?\s+by\b|"
    r"case\s+(?:notion|unit|grain)\s*(?:is\b|=|:)|"
    r"each\s+case\s+(?:is|represents)\b|as\s+(?:the|a)\s+case\s+(?:notion|unit)\b)", re.I
)


def case_mode(question, intent):
    """PURPOSE: Ground the frozen free-text Case intent in the original grouping instruction.
    INPUT: Verbatim request and validated minimal_intent reply. OUTPUT: Mode and routing evidence.
    """
    marker = GROUPING.search(question) or EXPLICIT_CASE.search(question)
    if marker:
        return "explicit", "literal_grouping_instruction"
    if not intent["case_intent"].strip():
        return "uncertain", "empty_frozen_case_intent"
    return "implicit", "inferred_case_intent_without_literal_grouping"


def event_card(definition):
    """PURPOSE: Carry only public event semantics and stored evidence status.
    INPUT: Indexed ED record. OUTPUT: Whitelisted semantic card with no execution rules or source rows.
    """
    semantics = definition.get("activity_semantics") or {}
    signature = definition.get("semantic_signature") or {}
    pairing = definition.get("timestamp_pairing") or {}
    time_source = definition.get("occurrence_time_source") or {}
    label = definition.get("activity_label") or definition.get("activity")
    fields = {
        "id": definition["id"],
        "label": label,
        "meaning": signature.get("description") or semantics.get("event_label"),
        "carrier_meaning": semantics.get("code_meaning"),
        "lifecycle": pairing.get("phase") or signature.get("transition"),
        "temporal_meaning": pairing.get("time_role") or signature.get("temporal_role")
                            or time_source.get("semantic_role") or time_source.get("role"),
        "extraction_status": definition.get("extraction_status"),
        "semantic_status": semantics.get("status"),
        "unresolved_reasons": definition.get("unresolved_reasons"),
    }
    # A repeated label adds no evidence. Retain differing carrier and event meanings.
    seen = set()
    for field in ("label", "meaning", "carrier_meaning"):
        value = fields[field]
        if value and value in seen:
            fields[field] = None
        elif value:
            seen.add(value)
    return {key: value for key, value in fields.items() if value}


def compact_evidence(lookup, case_ids):
    """PURPOSE: Build a global ED catalog and per-Case roles from the existing read-only index.
    INPUT: Open frozen lookup and ordered offered Case IDs. OUTPUT: Deduplicated EDs, ETs and mappings.
    """
    definitions = lookup.records("event_definitions", include_execution=False)
    events = {event["id"]: event for event in definitions}
    if len(events) != len(definitions):
        raise ValueError("Duplicate indexed Event Definition IDs")
    entities = lookup.records("entity_types", values=case_ids)
    if {entity["id"] for entity in entities} != set(case_ids):
        raise ValueError("Case menu and indexed entity IDs differ")
    adjacency = attribution_adjacency(lookup.records("relationships"))
    roles = documented_reference_roles(adjacency, {"columns": lookup.records("dd.columns")})

    evidence = {case_id: {} for case_id in case_ids}
    for association in lookup.records("event_entity_associations", axis="event", values=events):
        case_id, event_id = association["object_concept_id"], association["event_definition_id"]
        if case_id not in evidence:
            continue
        record = evidence[case_id].setdefault(event_id, {"associations": [], "paths": []})["associations"]
        values = {key: association[key] for key in (
            "object_role", "attribution_status", "lifecycle_membership", "structurally_attributable"
        ) if association.get(key) is not None}
        if values and values not in record:
            record.append(values)

    paths = lookup.records("attribution_paths", axis="case", values=case_ids, include_execution=False)
    by_id = {path["id"]: path for path in paths}
    for definition in definitions:
        # The frozen schema also stores some paths inside the ED record.
        for path in definition.get("concept_paths", []):
            if path.get("to") in evidence:
                by_id.setdefault(path["id"], {**path, "event_definition_id": definition["id"]})
    for path in by_id.values():
        case_id, event_id = path.get("to"), path["event_definition_id"]
        if case_id not in evidence or event_id not in events:
            continue
        review = (events[event_id].get("entity_reviews") or {}).get(case_id, {}).get(
            "attribution_paths", {}).get(path["id"], {})
        path_roles = [roles[edge]["role"] for edge in path.get("edge_ids", []) if edge in roles]
        proven_role = ((path.get("role_validation") or {}).get("reference") or {}).get("role")
        path_card = {"id": path["id"], "validation_status": path.get("validation_status"),
                     "roles": list(dict.fromkeys(role for role in (*path_roles, proven_role) if role))}
        path_card.update({f"review_{field}": review[field] for field in ("status", "role") if review.get(field)})
        evidence[case_id].setdefault(event_id, {"associations": [], "paths": []})["paths"].append(path_card)

    return {
        "case_entity_ids": list(case_ids),
        "entity_catalog": {
            entity["id"]: {key: entity[key] for key in ("canonical_name", "business_meaning",
                                                        "instance_granularity") if entity.get(key)}
            for entity in entities
        },
        "event_catalog": [event_card(event) for event in definitions],
        "attribution_evidence": evidence,
    }


def ordered_evidence(evidence, question, intent, encoder):
    """PURPOSE: Rank ED cards with the existing CPU ranker and carry the entire evidence inventory.
    INPUT: Canonical evidence, public request and intent, verified local encoder.
    OUTPUT: Evidence with only the ED catalog array permuted, plus a relevance status.
    """
    events = evidence["event_catalog"]
    query = "\n".join(filter(None, (question, intent["objective"], intent["activity_intent"])))
    fields = ("label", "meaning", "carrier_meaning", "lifecycle", "temporal_meaning")
    documents = [{"id": event["id"], "text": "\n".join(event[field] for field in fields if event.get(field))}
                 for event in events]
    if not documents or not query.strip():
        return evidence, "no_evidence_or_query"
    if encoder is None:
        raise ValueError("Implicit Case selection requires the pinned CPU encoder")
    ranked = rank_documents(query, documents, encoder=encoder)
    expected = {event["id"]: event for event in events}
    ids = [row["id"] for row in ranked]
    if not ranked:
        return evidence, "no_relevance_signal"
    if len(ids) != len(expected) or set(ids) != set(expected):
        raise ValueError("Ranking must preserve every Event Definition")
    if not any(row["similarity"]["rrf"] for row in ranked):
        return evidence, "no_relevance_signal"
    return {**evidence, "event_catalog": [expected[event_id] for event_id in ids]}, "ranked"


def case_payload(payload, evidence, encoder):
    """PURPOSE: Include the complete ordered ED evidence in the implicit Case request.
    INPUT: Case role payload, compact EEG evidence and model-compatible encoder.
    OUTPUT: Exact outgoing payload and ranking telemetry.
    """
    started = perf_counter()
    delivered, ranking = ordered_evidence(evidence, payload["original_request"], payload["intent"], encoder)
    audit = {"ranking": ranking, "ranking_seconds": perf_counter() - started, "applied": False}
    if not evidence["event_catalog"]:
        return payload, audit
    return {**payload, "activity_case_evidence": delivered}, {
        **audit, "applied": True, "candidate_sha256": fingerprint(evidence),
        "ed_order": [event["id"] for event in delivered["event_catalog"]],
    }
