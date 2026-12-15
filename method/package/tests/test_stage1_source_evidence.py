"""Verify source evidence and scoped replay in the existing Stage 1 roles."""

import json
from types import SimpleNamespace

from nl2eventlog.common.data_dictionary import normalize_dictionary
from nl2eventlog.step1_understand.interpret_carrier_evidence import interpret_relationships
from nl2eventlog.step1_understand.resolve_activity_meanings import _column_review_payload


def test_column_packet_is_name_independent_and_preserves_source_evidence():
    """PURPOSE: Preserve complete scoped statements even with custom evidence IDs.
    INPUT: Typed value selector, public DD and observed support. OUTPUT: Verbatim and role-scoped payload.
    """
    dictionary = normalize_dictionary({"measurements": {"id": "table-source",
        "description": "  한 행은 한 번의 측정을 나타낸다.  ", "columns": {
            "logged": {"id": "clock-source", "description": "  측정을 끝낸 시각. 기록 입력 시각과 별개다.  "},
            "category": {"id": "code-source", "description": "측정 분류.",
                         "code_meanings": {"1": "최초 측정", "2": "재측정"}},
        }}})
    binding = {"id": "E:measurements:unit", "table": "measurements",
               "alpha": {"kind": "value", "column": "category", "value": 1, "name": "Hypothesis"},
               "candidate_observations": [{"population_count": 7, "support_count": 6}]}
    timestamp = {"ts_id": "TS:measurements.logged", "columns": ["logged"], "parse_ratio": 1}
    payload = _column_review_payload(binding, timestamp, None, dictionary)
    assert payload["occurrence_condition"]["selector"] == {"kind": "value", "column": "category", "value": 1}
    assert payload["observations"] == binding["candidate_observations"]
    evidence = {item["id"]: item["text"] for item in payload["evidence"]}
    assert evidence["table-source"] == "  한 행은 한 번의 측정을 나타낸다.  "
    assert evidence["clock-source"] == "  측정을 끝낸 시각. 기록 입력 시각과 별개다.  "
    assert evidence["code-source:code:1"] == "최초 측정"
    assert "code-source:code:2" not in evidence
    assert "clock-source" in payload["clock_evidence_ids"]
    assert "code-source:code:1" in payload["carrier_evidence_ids"]


def test_pair_reply_preserves_interpreted_label_and_requires_both_source_scopes():
    """PURPOSE: Accept a cited multilingual name and reject a different value's citation.
    INPUT: Two typed candidates using one clock. OUTPUT: Only the fully grounded disposition applies.
    """
    records = []
    for raw, meaning in ((1, "코드 1은 최초 측정이다."), (2, "코드 2는 재측정이다.")):
        records.append((str(raw), {
            "value": raw, "clock": {"id": "clock-source", "definition": "측정을 마친 때이다."},
            "unit": {"columns": ["logged"], "semantic_role": "unknown"},
            "relationship": {"status": "unresolved"},
            "resolution": {"code_meaning": meaning,
                           "evidence": [{"id": f"category:code:{raw}", "text": meaning}]},
            "observation": {"population_count": 1, "support_count": 1},
        }))

    def create(**kwargs):
        """PURPOSE: Replay one correct and one cross-scope judgment. INPUT: Actual request. OUTPUT: SDK reply."""
        wire = kwargs["messages"][1]["content"].split("\n", 1)[1].rsplit("\n", 1)[0]
        first, second = json.loads(wire)["candidates"]
        choices = [{"id": row["id"], "decision": "actual", "label": "측정 완료",
                    "reason": "The source clock measures the end of the scoped measurement.",
                    "evidence_ids": [row["clock_evidence_ids"][0], first["value_evidence_ids"][0]]}
                   for row in (first, second)]
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(
            content=json.dumps({"decisions": choices})))], usage=None)

    client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
    audits = []
    interpret_relationships("measurements", "category", records, llm=client, model="fixture",
                            cache=None, audits=audits)
    assert records[0][1]["relationship"]["label"] == "측정 완료"
    assert records[1][1]["relationship"]["status"] == "unresolved"
    assert len(audits) == 1
