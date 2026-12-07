"""Regression tests for undefined versus conflicting AR assignments."""
from contextlib import closing
import sqlite3

from nl2eventlog.step1_understand.validate_event_attribution_paths import _validate_path
from nl2eventlog.step3_execute.compile_event_log_sql import event_to_case_loss


def validation(connection, joins, *, role_scope=None, applicability=None):
    """PURPOSE: Probe a small timed source. INPUT: SQL fixture, joins and optional declared scopes. OUTPUT: Stage 1 metrics."""
    result,_,_ = _validate_path(connection,{"table":"event","occurrence_time_source":{"columns":["ts"]}},
        ["id"],joins[-1]["right_table"],["id"],joins,type_tag=None,allow_many=False,
        role_scope=role_scope,applicability=applicability)
    return result


def test_optional_reverse_child_preserves_linked_rows_and_forward_breaks():
    """PURPOSE: Distinguish missing reverse child from broken required FK. INPUT: Mixed DB. OUTPUT: Narrow admission."""
    with closing(sqlite3.connect(":memory:")) as db:
        db.executescript("""
            CREATE TABLE event(id INTEGER PRIMARY KEY, parent_fk INTEGER, ts TEXT);
            CREATE TABLE parent(id INTEGER PRIMARY KEY);
            CREATE TABLE child(id INTEGER PRIMARY KEY, event_fk INTEGER UNIQUE REFERENCES event(id),
                               parent_fk INTEGER);
            INSERT INTO event VALUES (1,10,'2024-01-01'),(2,NULL,'2024-01-01'),(3,999,'2024-01-01');
            INSERT INTO parent VALUES (10);
            INSERT INTO child VALUES (100,1,10),(101,3,999);
        """)
        reverse={"left_table":"event","left_columns":["id"],"right_table":"child","right_columns":["event_fk"],
                 "direction":"parent_to_child","declared":True,"child_key_unique":True}
        forward={"left_table":"child","left_columns":["parent_fk"],"right_table":"parent","right_columns":["id"],
                 "direction":"child_to_parent","declared":True}
        result=validation(db,[reverse])
        assert result["passed"]
        assert result["matched_source_rows"]==2
        assert result["optional_reverse_child_rows"]==1
        assert result["unmatched_source_rows"]==1
        scoped = validation(db, [reverse], applicability={"base_path_id": "AP:fixture"})
        assert not scoped["passed"]
        assert scoped["unmatched_source_rows"] == 1
        assert "partial_reference_policy" not in scoped
        loss=validation(db,[reverse,forward])
        assert not loss["passed"]
        assert loss["unmatched_source_rows"]==2
        assert loss["optional_reverse_child_rows"]==1


def test_duplicate_cases_and_unconfirmed_empty_still_fail():
    """PURPOSE: Preserve conflicting Case assignments and empty gates. INPUT: Contradictory/empty joins. OUTPUT: Rejection."""
    with closing(sqlite3.connect(":memory:")) as db:
        db.executescript("""
            CREATE TABLE event(id INTEGER PRIMARY KEY, ts TEXT);
            CREATE TABLE child(id INTEGER PRIMARY KEY, event_fk INTEGER);
            INSERT INTO event VALUES (1,'2024-01-01'),(2,'2024-01-01');
            INSERT INTO child VALUES (100,1),(101,1);
        """)
        reverse={"left_table":"event","left_columns":["id"],"right_table":"child","right_columns":["event_fk"],
                 "direction":"parent_to_child","declared":True,"child_key_unique":True}
        result=validation(db,[reverse])
        assert not result["passed"] and result["ambiguous_source_rows"]==1
        db.execute("DELETE FROM child")
        empty=validation(db,[reverse])
        assert not empty["passed"] and empty["matched_source_rows"]==0
        assert event_to_case_loss({"event_rows":0,"linked_events":0,
                                   "optional_reverse_child_rows":2})=="unconfirmed_empty_event_source"
