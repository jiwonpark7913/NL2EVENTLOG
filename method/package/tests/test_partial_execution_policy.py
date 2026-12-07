"""Check that partial execution drops only identified event-local failures."""

from copy import deepcopy
import json

import pytest

from nl2eventlog.step2_retrieve_and_interpret.partial_execution import independent_selection, publish_partial
from nl2eventlog.step3_execute.execute_interpretation import localized_failures


VERIFIED = {'event_definition_id': 'ed:verified', 'path_id': 'path:verified'}
CANDIDATE = {'id': 'ed:pending', 'kind': 'event', 'label': 'Pending activity',
             'source_table': 'records', 'missing': ['time_not_validated']}
ORIGINAL = {'case_et_id': 'case:one', 'case_scope_id': '', 'selection_status': 'provisional',
            'events': [VERIFIED], 'provisional_events': [CANDIDATE['id']],
            'reason': 'unresolved_event_candidate'}


def test_only_original_verified_pairs_can_continue():
    """PURPOSE: Confirm the immutable selection and partial status. INPUT: Mixed plan. OUTPUT: Exact verified subset."""
    original = deepcopy(ORIGINAL)
    selected, diagnostic = independent_selection('Show events for each case.', original, [CANDIDATE])
    assert selected['selection_status'] == 'selected'
    assert selected['events'] == [VERIFIED]
    assert selected['case_et_id'] == original['case_et_id']
    assert original == ORIGINAL
    assert diagnostic['omitted_activities'][0]['reason'] == ['time_not_validated']
    result = {'status': 'accepted', 'partial_interpretation': diagnostic}
    assert publish_partial(result)['status'] == 'partial'
    assert publish_partial({**result, 'status': 'failed'})['status'] == 'failed'


@pytest.mark.parametrize(('question', 'extra', 'reason'), [
    ('For each record that was approved, show its events.', {}, 'unresolved_common_scope_or_filter'),
    ('Show both events.', {'global_filters': [{'requires': 'ed:pending'}]}, 'unresolved_common_scope_or_filter'),
    ('Show both events.', {'activity_dependencies': [['ed:pending', 'ed:verified']]},
     'unresolved_required_activity_dependency'),
    ('Show events for each record.', {'events': []}, 'no_independent_verified_events'),
    ('Show events for each record.', {'provisional_events': ['unknown']}, 'unclassified_interpretation_failure'),
])
def test_shared_or_unclassified_constraints_stop(question, extra, reason):
    """PURPOSE: Keep global and unclassified failures terminal. INPUT: Various blockers. OUTPUT: Unchanged stop."""
    original = ORIGINAL | extra
    selected, diagnostic = independent_selection(question, original, [CANDIDATE])
    assert selected == original
    assert diagnostic['blocker'] == reason


def test_unresolved_attribution_cannot_publish_an_incomplete_same_event_group():
    """PURPOSE: Retain other EDs when one ED has a coupled unresolved path. INPUT: Two EDs. OUTPUT: Independent ED."""
    link = {'id': 'path:pending', 'kind': 'attribution', 'label': 'Activity', 'source_table': 'records',
            'missing': 'functional attribution', 'event_definition_id': VERIFIED['event_definition_id']}
    second = {'event_definition_id': 'ed:independent', 'path_id': 'path:independent'}
    original = ORIGINAL | {'events': [VERIFIED, second], 'provisional_events': [link['id']]}
    selected, diagnostic = independent_selection('Show events for each case.', original, [link])
    assert selected['events'] == [second]
    assert diagnostic['omitted_activities'][1]['kind'] == 'coupled_attribution'


@pytest.mark.parametrize(('case_count', 'expected'), [
    (1, {'ed:summary': 'same_case_event_identity_conflict', 'ed:typed': 'same_case_event_identity_conflict'}),
    (2, {}),
])
def test_conflict_isolation_uses_existing_identity_and_never_selects_a_winner(case_count, expected):
    """PURPOSE: Require same-Case proof for every existing conflict. INPUT: ESpec/diagnostic. OUTPUT: Whole ED group."""
    conflict = {'event_id': json.dumps(['records', [1], 'record_clock']), 'variants': 2, 'case_count': case_count}
    rules = [{'source_event_definition_id': ed, 'source_id': 'source', 'physical_occurrence_discriminator': clock}
             for ed, clock in [('ed:summary', 'record_clock'), ('ed:typed', 'record_clock'),
                               ('ed:independent', 'other_clock')]]
    report = {'failure_codes': ['sql_execution_failed'], 'execution': {'issues': [{
        'evidence': {'error': 'Event identity conflicts: ' + json.dumps([conflict])}}]}}
    outcome = {'es': {'event_rules': rules, 'event_sources': {'source': {'table': 'records'}}},
               'execution_review': {'report': report}}
    assert localized_failures(outcome) == expected
