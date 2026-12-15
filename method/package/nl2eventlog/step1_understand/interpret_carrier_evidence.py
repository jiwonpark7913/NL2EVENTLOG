"""Ground carrier identification and value/clock interpretation in public metadata."""

from copy import deepcopy
from json import dumps, loads
import re
from time import perf_counter

from jsonschema import Draft202012Validator

from nl2eventlog.common.llm_usage import chat_settings
from nl2eventlog.common.prompt_loader import load_prompt
from nl2eventlog.common.schema_metadata import stable_id
from nl2eventlog.step1_understand.resolve_activity_meanings import activity_label_issue
from nl2eventlog.step1_understand.evidence_spans import evidence_spans, resolve_spans

VERSION = "carrier-identification-v6-scoped-evidence"
BATCH_SIZE = 20


def _record(fields):
    """PURPOSE: Define a closed JSON record. INPUT: Field schemas. OUTPUT: Required record schema."""
    return {"type": "object", "properties": fields, "required": list(fields),
            "additionalProperties": False}


_STRING = {"type": "string"}

_TASKS = {
    "event_encoding_identification": ["carrier", "attribute", "unresolved"],
    "carrier_value_semantics": ["supported", "unresolved"],
    "carrier_value_timestamp_relationship": ["actual", "unrelated", "unresolved"],
}


def _literal(value, text):
    """PURPOSE: Match a complete observed value or identifier. INPUT: Value, prose. OUTPUT: Exact-token match."""
    return bool(re.search(r"(?<!\w)" + re.escape(str(value)) + r"(?!\w)", text))


def activity_tokens(text):
    """PURPOSE: Compare activity-specific words when a reviewer chooses among competing clocks.
    INPUT: Human activity name or exact clock quote. OUTPUT: Conservative inflection-normalized words.
    Generic clock/record wording cannot justify a competing timestamp.
    """
    generic = {'actual', 'utc', 'time', 'date', 'timestamp', 'occurrence', 'event', 'activity',
               'when', 'the', 'was', 'were', 'for', 'this', 'that', 'row', 'record', 'recorded', 'of', 'at'}
    phases = {'completion': 'complete', 'completed': 'complete', 'complete': 'complete',
              'finish': 'complete', 'finished': 'complete', 'finishing': 'complete',
              'start': 'start', 'started': 'start', 'starting': 'start',
              'begin': 'start', 'began': 'start', 'beginning': 'start'}
    return {phases.get(w, re.sub(r'(?:ing|ed|s)$', '', w)) for w in re.findall(r'[a-z]+', text.casefold())
            if len(w) > 2 and w not in generic}


def supported_value_citations(raw, label, citations):
    """PURPOSE: Preserve a grounded concise label without requiring a literal copy.
    INPUT: Exact observed code, proposed label and already scoped source spans.
    OUTPUT: Literal support or an explicit trigger clause with an equivalent action label.
    """
    if activity_label_issue(label, identifier_values=[raw]):
        return []

    def action_words(text):
        """PURPOSE: Compare wording with only grammatical variation removed.
        INPUT: Action phrase. OUTPUT: Ordered tokens preserving negation and modifiers.
        """
        words = re.findall(r"[^\W_]+", text.casefold())
        grammar = {"a", "an", "the", "is", "are", "was", "were", "has", "have", "been"}
        return tuple(tuple(sorted(activity_tokens(word))) or (word,) for word in words if word not in grammar)

    result = []
    for citation in citations:
        text = citation["quote"]
        if not _literal(raw, text):
            continue
        # Trigger and recorded code are joined explicitly by the source statement.
        trigger = re.fullmatch(
            r"\s*(?:when|once|if|after)\s+([^,]+),\s+(?:the\s+)?"
            r"(?:[\w-]+\s+){0,3}(?:records?|stores?|logs?|writes?)\s+([^.!?]+)[.!?]?\s*",
            text, re.I)
        if trigger and trigger[2].strip(" \"'") == str(raw):
            if action_words(label) == action_words(trigger[1]):
                result.append(citation)
        elif _literal(label.casefold(), text.casefold()):
            result.append(citation)
    return result


def _review(task, candidates, evidence, context, llm, model, cache, audits):
    """PURPOSE: Ask for cited semantic decisions for existing IDs, without proposing selectors or SQL.
    INPUT: Task, bounded candidates, public source text and client/cache.
    OUTPUT: Individually valid decisions with restored literal evidence and a rejection or missing-decision audit.
    """
    if llm is None or not candidates:
        return {}
    instructions = load_prompt("step1_understand", "interpret_carrier_evidence").split("\n## ")
    task_instruction = next(section.split("\n", 1)[1] for section in instructions[1:]
                            if section.split("\n", 1)[0] == task)
    instruction = instructions[0] + "\n" + task_instruction
    ids = {str(index): candidate for index, candidate in enumerate(candidates, 1)}
    spans = evidence_spans(evidence)
    source_handles = {source: [key for key, span in spans.items() if span["evidence_id"] == source]
                      for source in evidence}
    offered = {identifier: [key for source in candidate["evidence_ids"] for key in source_handles.get(source, [])]
               for identifier, candidate in ids.items()}
    wire_candidates = []
    for identifier, candidate in ids.items():
        presented = {**candidate, "id": identifier, "evidence_ids": offered[identifier]}
        if task == "event_encoding_identification":
            presented["column_evidence_ids"] = source_handles.get(candidate["id"], [])
        if "clock_evidence_id" in presented:
            presented["clock_evidence_ids"] = source_handles[presented.pop("clock_evidence_id")]
            presented["value_evidence_ids"] = [
                span for ref in candidate["value_evidence_ids"] for span in source_handles.get(ref, [])]
        wire_candidates.append(presented)
    payload = {"task": task, "context": context, "candidates": wire_candidates,
               "evidence": {key: span["quote"] for key, span in spans.items()}}
    fields = {"id": _STRING,
              "decision": {"type": "string", "enum": _TASKS[task]},
              "evidence_ids": {"type": "array", "items": _STRING}}
    if task in {"carrier_value_semantics", "carrier_value_timestamp_relationship"}:
        fields.update(label=_STRING, reason=_STRING)
    choice = _record(fields)
    schema = _record({"decisions": {"type": "array", "items": choice}})
    key = stable_id(VERSION, [model, instruction, dumps(payload, default=str), schema])
    audit = {"kind": task, "table": context["table"], "model": model, "prompt_version": VERSION,
             "cache_key": key, "cache_hit": False, "usage": {}, "errors": [],
             "requested_candidate_ids": [candidate["id"] for candidate in candidates],
             "carrier_column": context.get("carrier_column")}
    audits.append(audit)
    started = perf_counter()
    try:
        if cache is not None and key in cache:
            value, audit["cache_hit"] = deepcopy(cache[key]), True
        else:
            response = llm.chat.completions.create(model=model, **chat_settings(model), messages=[
                {"role": "system", "content": instruction},
                {"role": "user", "content": "<runtime_data>\n" + dumps(payload, ensure_ascii=False, default=str)
                 + "\n</runtime_data>"}], response_format={"type": "json_schema", "json_schema": {
                     "name": "carrier_evidence", "strict": True, "schema": schema}})
            usage = getattr(response, "usage", None)
            audit["usage"] = {"input_tokens": getattr(usage, "prompt_tokens", 0) or 0,
                              "output_tokens": getattr(usage, "completion_tokens", 0) or 0}
            message = response.choices[0].message
            if getattr(message, "refusal", None):
                raise ValueError("model_refusal")
            value = loads(message.content)
        Draft202012Validator(_record({"decisions": {"type": "array", "items": {"type": "object"}}})).validate(value)
        submitted = value["decisions"]
        # Saved literal-only responses remain revalidatable against their previous proof.
        local_choice = dict(choice, required=[key for key in choice["required"] if key != "reason"])
        if task == "carrier_value_timestamp_relationship":
            local_choice = choice
        validator = Draft202012Validator(local_choice)
        counts = {}
        for item in submitted:
            identifier = item.get("id")
            if isinstance(identifier, str):
                counts[identifier] = counts.get(identifier, 0) + 1
        valid = []
        for item in submitted:
            if validator.is_valid(item):
                valid.append(item)
            else:
                audit["errors"].append({"reason": "invalid_independent_decision"})
        submitted = valid
        audit["missing_candidate_ids"] = [candidate["id"] for identifier, candidate in ids.items()
                                          if identifier not in {item["id"] for item in submitted}]
        decisions = {}
        for item in submitted:
            candidate = ids.get(item["id"])
            if candidate is None or counts[item["id"]] != 1:
                audit["errors"].append({"id": item["id"], "reason": "unknown_or_duplicate_candidate"})
                continue
            cites = resolve_spans(item["evidence_ids"], spans, offered[item["id"]])
            if cites is None and (item["evidence_ids"] or item["decision"] != "unresolved"):
                audit["errors"].append({"id": item["id"], "reason": "unverified_candidate_citation"})
                continue
            decisions[candidate["id"]] = {**item, "citations": cites or []}
        if cache is not None and not audit["missing_candidate_ids"] and not audit["errors"]:
            cache[key] = deepcopy(value)
        audit["validated_decisions"] = list(decisions)
        return decisions
    except Exception as error:
        audit["errors"].append(type(error).__name__)
        audit["missing_candidate_ids"] = audit["requested_candidate_ids"]
        return {}
    finally:
        audit["elapsed_seconds"] = perf_counter() - started


def identify_carriers(table, evaluations, profiles, columns, table_doc, clocks, *, llm, model, cache, audits):
    """PURPOSE: Admit a column as an occurrence discriminator before reading its complete domain.
    INPUT: Bounded profiles, rule evaluations and public table/clock/column definitions.
    OUTPUT: Updates admission and citations for confirmed carriers; ambiguous columns stay unadmitted.
    """
    table_ref = table_doc.get("id", table.id)
    table_text = table_doc.get("definition", "")
    evidence = {table_ref: table_text} if table_text else {}
    candidates = []
    for item in evaluations:
        if item["accepted"] or not item["plausible_carrier"]:
            continue
        column = columns.get((table.name, item["column"]), {})
        text = column.get("definition", "")
        if not text or "identifier_key_without_activity_code_evidence" in item["rejection_reasons"]:
            continue
        evidence[item["column_id"]] = text
        candidates.append({"id": item["column_id"], "column": item["column"],
                           "distinct_count": item["distinct_count"],
                           "sample": profiles[item["column"]]["frequent_values"][:5],
                           "storage_types": profiles[item["column"]]["storage_types"],
                           "declared_type": next(c.declared_type for c in table.columns if c.name == item["column"]),
                           "evidence_ids": [item["column_id"], *([table_ref] if table_text else [])]})
    decisions = _review("event_encoding_identification", candidates, evidence, {
        "table": table.name, "table_description": table_text, "timestamp_descriptions": clocks,
        "primary_key": table.primary_key, "foreign_keys": table.foreign_keys,
        "unique_keys": table.unique_keys}, llm, model, cache, audits)
    for item in evaluations:
        choice = decisions.get(item["column_id"])
        if not choice:
            continue
        cited_column = any(c["evidence_id"] == item["column_id"] for c in choice["citations"])
        if choice["decision"] == "carrier" and cited_column:
            item.update(accepted=True, evidence_status="supported", admission="cited_model",
                        admission_citations=choice["citations"])
        elif choice["decision"] == "attribute" and cited_column:
            item.update(evidence_status="rejected", admission="cited_non_carrier",
                        admission_citations=choice["citations"])


def interpret_values(table, column_doc, resolutions, *, llm, model, cache, audits):
    """PURPOSE: Resolve missing value meanings in batches before constructing any ED.
    INPUT: Admitted carrier, observed typed values paired with deterministic resolutions.
    OUTPUT: Updates only unresolved, exactly cited values; preserves all conflicts and unknowns.
    """
    evidence, candidates, by_id = {}, [], {}
    for index, (raw, resolution) in enumerate(resolutions):
        if resolution["status"] != "unresolved":
            continue
        scoped = {e["id"]: e["text"] for e in resolution["evidence"]
                  if _literal(raw, e["text"]) and len(e["text"].strip()) > len(str(raw)) + 4}
        if scoped:
            value_id = str(index)
            by_id[value_id] = (raw, resolution)
            evidence.update(scoped)
            candidates.append({"id": value_id, "raw_value": raw, "evidence_ids": list(scoped)})
    for offset in range(0, len(candidates), BATCH_SIZE):
        group = candidates[offset:offset + BATCH_SIZE]
        scoped = {ref: evidence[ref] for item in group for ref in item["evidence_ids"]}
        decisions = _review("carrier_value_semantics", group, scoped, {
            "table": table, "carrier_column": column_doc["column"]}, llm, model, cache, audits)
        if llm is not None:
            for candidate in group:
                _, resolution = by_id[candidate["id"]]
                resolution["reviewed_evidence_ids"] = sorted(candidate["evidence_ids"])
        for identifier, decision in decisions.items():
            raw, resolution = by_id[identifier]
            label = decision["label"].strip()
            if decision["decision"] != "supported":
                resolution["review_status"] = "model_unresolved"
                continue
            if decision.get("reason", "").strip() and not activity_label_issue(label, identifier_values=[raw]):
                citations = [c for c in decision["citations"] if _literal(raw, c["quote"])]
            else:
                citations = supported_value_citations(raw, label, decision["citations"])
            if not citations:
                resolution["review_status"] = "meaning_evidence_rejected"
                continue
            reference = f"{column_doc['id']}:interpreted:{raw}"
            resolution.update(status="supported", code_meaning=label, method="evidence_grounded_llm",
                              citations=citations, review_status="supported")
            resolution["evidence"].extend({"kind": "llm_citation", "id": reference, "text": c["quote"],
                                           "source_evidence_id": c["evidence_id"]} for c in citations)


def interpret_relationships(table, column, pending, *, llm, model, cache, audits,
                            table_doc=None, carrier_doc=None, source=None):
    """PURPOSE: Interpret unresolved value/clock links with separate clock and value evidence.
    INPUT: Typed selector/clock pairs with observed support, original DD and optional physical schema.
    OUTPUT: Updates each reviewed pair with the cited disposition and the model's activity name.
    """
    for offset in range(0, len(pending), BATCH_SIZE):
        group = pending[offset:offset + BATCH_SIZE]
        evidence = {}
        candidates = []
        for identifier, row in group:
            value_evidence = {e["id"]: e["text"] for e in row["resolution"]["evidence"]
                              if e["id"].endswith(":" + str(row["value"])) or _literal(row["value"], e["text"])}
            clock_ref = row["clock"]["id"]
            evidence.update(value_evidence)
            evidence[clock_ref] = row["clock"]["definition"]
            context_refs = []
            for document in (table_doc, carrier_doc):
                if document and document.get("id") and document.get("definition"):
                    evidence[document["id"]] = document["definition"]
                    context_refs.append(document["id"])
            candidates.append({"id": identifier, "raw_value": row["value"], "value_meaning": row["resolution"]["code_meaning"],
                               "timestamp_columns": row["unit"]["columns"], "clock_role": row["unit"]["semantic_role"],
                               "timestamp_format": row["unit"].get("detected_format"),
                               "observation": row.get("observation", {}),
                               "value_evidence_ids": list(value_evidence),
                               "clock_evidence_id": clock_ref,
                               "evidence_ids": list(dict.fromkeys([clock_ref, *value_evidence, *context_refs]))})
        results = _review("carrier_value_timestamp_relationship", candidates, evidence, {
            "table": table, "carrier_column": column,
            "code_lifecycle": (carrier_doc or {}).get("code_lifecycle", {}),
            "primary_key": source.primary_key if source else [],
            "foreign_keys": source.foreign_keys if source else []}, llm, model, cache, audits)
        by_id = {candidate["id"]: candidate for candidate in candidates}
        for identifier, row in group:
            if llm is not None:
                row["relationship"]["review_attempted"] = True
            decision = results.get(identifier)
            if not decision:
                continue
            cited = {c["evidence_id"] for c in decision["citations"]}
            if (row["clock"]["id"] not in cited or not cited.intersection(by_id[identifier]["value_evidence_ids"])
                    or not decision["reason"].strip()):
                continue
            relationship = row["relationship"]
            if decision["decision"] == "unrelated":
                relationship.update(status="excluded", reason="cited_clock_not_for_value")
            if decision["decision"] == "actual":
                label = decision["label"].strip()
                if activity_label_issue(label, identifier_values=[row["value"]]):
                    continue
                relationship.update(status="supported", reason="cited_value_timestamp_relationship",
                                    label=label, citations=decision["citations"])
