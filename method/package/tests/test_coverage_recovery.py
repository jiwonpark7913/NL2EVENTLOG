"""Regression fixtures for source-local occurrence evidence and attribution diagnostics."""

from contextlib import closing
import sqlite3

from nl2eventlog.common.attribution_policy import reference_path_row_states
from nl2eventlog.step1_understand.carrier_timestamp_binding import (
    carrier_clock_relationship, documented_work_endpoints,
)
from nl2eventlog.step1_understand.detect_and_normalize_timestamps import timestamp_semantic_role
from nl2eventlog.step1_understand.resolve_activity_meanings import occurrence_evidence


def test_column_occurrence_ignores_other_columns_snapshot():
    """PURPOSE: Verify that snapshot evidence applies at the selector's scope.
    INPUT: A lifecycle clock and current-state statements with different column scopes.
    OUTPUT: The unrelated snapshot is ignored and same-column or whole-table evidence still blocks.
    """
    column = {'column': 'accepted_at', 'definition': 'When the transfer was accepted.'}
    timestamp = timestamp_semantic_role('transfers', ['accepted_at'], column)
    binding = {'alpha': {'kind': 'column'}, 'activity_label': 'Transfer accepted'}
    status = {'column': 'state', 'text': 'Current observed transfer state.'}
    assert occurrence_evidence(binding, timestamp, {}, column,
                               additional_evidence=[status])['status'] == 'supported'
    for scope in ('accepted_at', None):
        assert occurrence_evidence(binding, timestamp, {}, column,
                                   additional_evidence=[status | {'column': scope}])['status'] == 'unresolved'


def test_assigned_work_type_has_distinct_actual_phases():
    """PURPOSE: Bind assigned work codes to independent occurrence clocks.
    INPUT: Synthetic task dictionary, one work code, and six clock descriptions.
    OUTPUT: Issuance, start and completion are distinct. Plans, failure and reporting stay out.
    """
    samples = {
        'issued_at': 'Task issuance time.',
        'began_at': 'When the technician began the assigned work.',
        'done_at': 'Successful completion of the work.',
        'failed_at': 'Time when work ended unsuccessfully.',
        'scheduled_at': 'Scheduled completion time of the work.',
        'reported_at': 'Time when completion was reported.',
    }
    clocks = {col: (timestamp_semantic_role('jobs', [col], {'definition': text}) | {'columns': [col]}, text)
              for col, text in samples.items()}
    phases = documented_work_endpoints('One work order attempt per row.', clocks.values())
    assert phases == {'issue', 'start', 'complete'}
    alpha = {'column': 'task_type', 'value': 'WELD'}
    meaning = {'status': 'supported', 'code_meaning': 'Welding'}
    carrier = {'definition': 'Type of assigned work. WELD: Welding.'}
    for col, (unit, text) in clocks.items():
        relation = carrier_clock_relationship(unit, {'definition': text}, carrier, alpha, meaning, {},
                                              work_endpoints=phases)
        expected = {'issued_at': 'Welding issued', 'began_at': 'Welding started',
                    'done_at': 'Welding completed'}.get(col)
        assert relation.get('label') == expected
    unit, text = clocks['done_at']
    unrelated = {'definition': 'Type of material. WELD: Alloy.'}
    relation = carrier_clock_relationship(unit, {'definition': text}, unrelated, alpha, meaning, {},
                                          work_endpoints=phases)
    assert relation['status'] == 'unresolved'


def test_documented_action_clock_ignores_null_guidance_for_code_events():
    """PURPOSE: Use the same DD assertion for clock proof and code association.
    INPUT: Equivalent occurrence prose, a planned clock and an unresolved code.
    OUTPUT: Null guidance leaves the proof unchanged, and unsupported pairs stay blocked.
    """
    carrier = {'definition': 'Activity code.'}
    alpha = {'column': 'action_code', 'value': 'A'}
    meaning = {'status': 'supported', 'code_meaning': 'Approved'}
    base = 'Actual UTC time when the event occurred.'
    for text in (base, base + ' NULL when unavailable.'):
        clock = {'definition': text}
        unit = timestamp_semantic_role('operations', ['action_at'], clock) | {'columns': ['action_at']}
        relation = carrier_clock_relationship(unit, clock, carrier, alpha, meaning, {})
        assert relation['status'] == 'supported'
        assert relation['label'] == 'Approved'
        unresolved = carrier_clock_relationship(unit, clock, carrier, alpha,
                                                meaning | {'status': 'unresolved'}, {})
        assert unresolved['status'] == 'unresolved'

    clock = {'definition': 'Scheduled time of the event. NULL when unavailable.'}
    unit = timestamp_semantic_role('operations', ['action_at'], clock) | {'columns': ['action_at']}
    assert carrier_clock_relationship(unit, clock, carrier, alpha, meaning, {})['status'] == 'excluded'


def test_missing_reverse_child_distinguished_from_forward_fk_loss():
    """PURPOSE: Separate optional reverse membership from a broken forward FK.
    INPUT: A synthetic parent and child with one absent child and one orphan.
    OUTPUT: The two missing links retain the unmatched gate but have distinct diagnostics.
    """
    with closing(sqlite3.connect(':memory:')) as db:
        db.executescript("""
            CREATE TABLE jobs (id INTEGER PRIMARY KEY);
            CREATE TABLE receipts (id INTEGER PRIMARY KEY, job INTEGER UNIQUE REFERENCES jobs(id));
            INSERT INTO jobs VALUES (1), (2);
            INSERT INTO receipts VALUES (11, 1), (12, 3), (13, NULL);
        """)
        reverse = {'left_table': 'jobs', 'left_columns': ['id'], 'right_table': 'receipts',
                   'right_columns': ['job'], 'direction': 'parent_to_child'}
        forward = {'left_table': 'receipts', 'left_columns': ['job'], 'right_table': 'jobs',
                   'right_columns': ['id'], 'direction': 'child_to_parent'}
        inverse = reference_path_row_states(db, 'jobs', [reverse], ['id'], row_key_columns=['id'])
        direct = reference_path_row_states(db, 'receipts', [forward], ['id'], row_key_columns=['id'])
    assert (inverse['unmatched_reference_rows'], inverse['missing_reverse_child_rows']) == (1, 1)
    assert (direct['unmatched_reference_rows'], direct['missing_reverse_child_rows'],
            direct['null_reference_rows']) == (1, 0, 1)


def test_nominal_milestone_preserves_explicit_actual_label():
    """PURPOSE: Preserve the established label and recognize new nominal lifecycle wording.
    INPUT: Timestamp descriptions using explicit actual or noun-first wording. OUTPUT: Names and eligibility.
    """
    from nl2eventlog.step1_understand.interpret_event_definitions import _activity_name_from_timestamp

    unit = {'columns': ['clock']}
    doc = {'definition': 'Actual warranty work completion time.'}
    assert _activity_name_from_timestamp(unit, doc) == 'Warranty Work Completion'
    for text, label in {'Task issuance time.': 'Task issuance',
                        'Creation of the transfer instruction.': 'Transfer instruction creation'}.items():
        doc = {'definition': text}
        assert timestamp_semantic_role('jobs', ['clock'], doc)['semantic_role'] == 'business_occurrence'
        assert _activity_name_from_timestamp(unit, doc) == label
