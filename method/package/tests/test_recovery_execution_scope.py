"""Regress compiler/validator scope agreement on a synthetic composite reference."""

from contextlib import closing
import sqlite3

from nl2eventlog.step1_understand.detect_and_normalize_timestamps import timestamp_semantic_role
from nl2eventlog.step3_execute.compile_event_log_sql import event_to_case_loss
from nl2eventlog.step3_execute.retrieve_extraction_bindings import _rule_probe


def test_selected_occurrence_probe_keeps_broken_reference(tmp_path):
    """PURPOSE: Separate absent optional roles from real attribution loss. INPUT: Synthetic SQLite rows.
    OUTPUT: Broken non-null compound FK still fails while a null clock and absent role are skipped.
    """
    with closing(sqlite3.connect(tmp_path / 'public.sqlite')) as conn:
        conn.executescript("""
            CREATE TABLE cases (region TEXT, seq INT, PRIMARY KEY(region, seq));
            INSERT INTO cases VALUES ('a',1),('b',2);
            CREATE TABLE records (id INTEGER PRIMARY KEY, region TEXT, seq INT, t TEXT, code TEXT,
              FOREIGN KEY(region,seq) REFERENCES cases(region,seq));
            INSERT INTO records VALUES
                (1,'a',1,'2025-01-01 08:00:00','done'),(2,'b',NULL,'2025-01-01 08:00:00','done'),
                (3,'a',7,'2025-01-01 08:00:00','done'),(4,'a',9,NULL,'done'),
                (5,'a',9,'2025-01-01 08:00:00','new');
        """)
        edge = {'left_table': 'records', 'left_columns': ['region', 'seq'],
                'right_table': 'cases', 'right_columns': ['region', 'seq']}
        scope = {'activity': {'kind': 'value_mapping', 'column': 'code'}, 'nullable_reference': True,
                 'case_selection': {'kind': 'all_cases'}}
        args = (conn, {'source_table': 'records'}, {'table': 'cases', 'columns': ['region', 'seq']},
                [edge], {'key_columns': ['id']}, {'kind': 'direct', 'column': 't'})
        predicate = {'kind': 'equals', 'column': 'code', 'value': 'done'}
        probe = _rule_probe(*args, source_condition=predicate, execution_scope=scope)
        assert (probe['event_rows'], probe['linked_events'], probe['null_reference_rows'],
                probe['unmatched_reference_rows']) == (2, 1, 1, 1)
        assert event_to_case_loss(probe) == 'event_to_case_loss'
        conn.execute('DELETE FROM records WHERE id=3')
        probe = _rule_probe(*args, source_condition=predicate, execution_scope=scope)
        assert (probe['event_rows'], probe['linked_events'], probe['null_reference_rows'],
                probe['unmatched_reference_rows']) == (1, 1, 1, 0)
        assert event_to_case_loss(probe) is None
        assert event_to_case_loss(_rule_probe(*args, source_condition=predicate,
            execution_scope=scope | {'nullable_reference': False})) == 'event_to_case_loss'


def test_documented_nominal_milestones_and_boundaries_are_distinct():
    """PURPOSE: Distinguish public actions, reporting and interval bounds. INPUT: Generic descriptions. OUTPUT: Clock roles."""
    samples = {'Registration time of the repair order.': 'business_occurrence',
               'End of processing for the inspection request.': 'business_occurrence',
               'Time of the movement at the site.': 'business_occurrence',
               'Scheduled registration time of the repair order.': 'scheduled_time',
               'First instant of the accounting interval (inclusive).': 'non_event_time',
               'End boundary of the fiscal window (exclusive).': 'non_event_time',
               'Time when a failed check was reported.': 'business_occurrence',
               'Time when the database received the report.': 'recorded_time'}
    for definition, role in samples.items():
        assert timestamp_semantic_role('t', ['clock'], {'definition': definition})['semantic_role'] == role
