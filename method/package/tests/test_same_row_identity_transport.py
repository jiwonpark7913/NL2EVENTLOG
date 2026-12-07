"""Regression controls for verified same-row identity transport."""

from contextlib import closing
import sqlite3

import pytest

from nl2eventlog.common.data_dictionary import normalize_dictionary
from nl2eventlog.common.database_io import read_physical_schema
from nl2eventlog.step1_understand.assemble_evidence_graph import build_table_key_records
from nl2eventlog.step1_understand.eeg_configuration import DbuConfig
from nl2eventlog.step1_understand.identify_and_classify_entities import (
    discover_identification_targets, resolve_instance_identity,
)
from nl2eventlog.step1_understand.profile_table_keys import profile_keys


@pytest.mark.parametrize(("rows", "supported"), [
    ([(1, "A-1"), (2, "B-2")], True),
    ([(1, None), (2, "B-2")], False),
    ([], False),
])
def test_same_row_alternate_identifier_proves_opaque_key(tmp_path, rows, supported):
    """PURPOSE: Require a declared and complete same-row alternate identifier for opaque PK transport.
    INPUT: Independently declared PK/UNIQUE fixture with optional NULL. OUTPUT: One direct provider or none.
    """
    database = tmp_path / "catalog.sqlite"
    with closing(sqlite3.connect(database)) as connection:
        connection.execute("CREATE TABLE resource (id INTEGER PRIMARY KEY, business_no TEXT UNIQUE)")
        connection.executemany("INSERT INTO resource VALUES (?, ?)", rows)
        connection.commit()
    dd = normalize_dictionary({"resource": {"description": "One service account, containing attributes.",
        "columns": {"id": {"description": "Internal storage row key."},
                    "business_no": {"description": "Alternate identifier of the service account."}}}})
    schema, _ = read_physical_schema(database, dd)
    profiles = profile_keys(database, schema)
    objects = build_table_key_records(schema, dd, profiles)
    targets = discover_identification_targets(database, schema, dd, objects, profiles, [])
    local = {tuple(t["source"]["columns"]): t for t in targets}
    local[("id",)].update(representation_role="storage_record", status="rejected")
    local[("business_no",)].update(representation_role="alternate_identifier", status="supported",
                                  business_meaning="service account", instance_granularity="one service account")
    maps, decisions, _, projections, complete = resolve_instance_identity(
        database, {local[("business_no",)]["id"]}, targets, objects, schema, dd,
        [], DbuConfig(), None, None)
    assert complete == supported
    assert not projections and not decisions
    if supported:
        assert len(maps) == 1 and maps[0]["key_columns"] == ["id"]
        assert maps[0]["identification_target_id"] == local[("business_no",)]["id"]
        assert maps[0]["validation"]["identity_basis"] == "same_row_complete_alternate_identifier"
    else:
        assert maps == []
