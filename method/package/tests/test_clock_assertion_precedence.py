"""Independently regress the precedence of occurrence assertions over topic labels."""

import pytest

from nl2eventlog.step1_understand.detect_and_normalize_timestamps import occurrence_time_policy, timestamp_semantic_role


@pytest.mark.parametrize('definition,activity,expected', [
    ('Time when the authorization was not issued.', 'Authorization issued', 'unknown'),
    ('Time when work may have finished.', 'Work completion', 'unknown'),
    ('This field reports an estimate of completion time.', 'Completion', 'estimated_time'),
    ('When the check was scheduled.', 'Check performed', 'scheduled_time'),
    ('The time the row was saved.', 'Authorization issued', 'recorded_time'),
    ('Completion date, not an event timestamp.', 'Completion', 'non_event_time'),
    ('Time when the authorization was issued, not when its row was updated.', 'Authorization issued', 'business_occurrence'),
    ('Time when the authorization was issued. NULL if one was not issued.', 'Authorization issued', 'business_occurrence'),
    ('Actual recharge time as opposed to the estimated completion time.', '', 'business_occurrence'),
    ('', 'Authorization issued', 'business_occurrence'),
])
def test_dictionary_occurrence_assertion_controls_clock_eligibility(definition, activity, expected):
    """PURPOSE: Preserve real activity clocks while rejecting conflicting evidence despite a topic label.
    INPUT: Independent source dictionary forms. OUTPUT: Deterministic role and occurrence eligibility.
    """
    role = timestamp_semantic_role('observations',['observed_at'],{'definition':definition,'event_activity':activity})
    assert role['semantic_role'] == expected
    assert occurrence_time_policy(role)['eligible'] is (expected == 'business_occurrence')


@pytest.mark.parametrize('prose,supported', [
    ('Time when the permit was issued.', True),
    ('Time when the permit was issued. NULL if a permit was not issued.', True),
    ('Time when the permit may have been issued.', False),
    ('Time when the permit was not issued.', False),
])
def test_review_reads_complete_clock_evidence_before_promoting(prose, supported):
    """PURPOSE: Resist a selective quote that removes uncertainty from the actual source evidence.
    INPUT: Identical topic and citation prefix plus independent clock statements.
    OUTPUT: Both column review and ED-repair validation agree on whether a positive role can be issued.
    """
    from types import SimpleNamespace
    import json

    from nl2eventlog.step1_understand.resolve_activity_meanings import _llm_column_resolution
    from nl2eventlog.step1_understand.validate_event_review_patches import revised_time_units

    cited = {'evidence_id':'C:permits.stamp:definition','quote':'Time when the permit'}
    evidence = [{'id':cited['evidence_id'],'table':'permits','column':'stamp','text':prose}]
    unit = {'ts_id':'TS:permits.stamp','columns':['stamp'],'semantic_role':'unknown','role_status':'unknown'}
    revision = {'timestamp_unit_id':unit['ts_id'],'role':'business_occurrence','citations':[cited]}
    roles, errors = revised_time_units([revision],{'table':{'name':'permits'},'evidence':evidence,'timestamps':[unit]})
    assert (roles[unit['ts_id']]['semantic_role']=='business_occurrence') is supported
    assert (not errors) is supported
    response = {'status':'supported','activity_name':'Permit issued','occurrence':'supported',
                'time_role':'business_occurrence','citations':[cited],'reason':'The field is about the permit.'}

    def create(**kwargs):
        """PURPOSE: Supply a schema-valid but potentially unsupported judgment. INPUT: SDK wire. OUTPUT: Local response."""
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps(response),refusal=None))])

    client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
    result, audit = _llm_column_resolution({'event_definition_id':'permit_stamp','table':'permits',
                                            'timestamp_unit':unit,'evidence':evidence},client,'fixture',{})
    assert audit['validated'] is supported
    assert (result is not None) is supported


def test_fresh_graph_does_not_materialize_hedged_milestone(tmp_path):
    """PURPOSE: Validate the normal Step 1 construction entry point against a misleading activity label.
    INPUT: Synthetic permit row, an actual clock, a hedged clock and an estimate clock.
    OUTPUT: Only the actual milestone is executable; every nullable and speculative clock remains fail-closed.
    """
    from contextlib import closing
    import sqlite3

    from examples.run import ExampleClient
    from nl2eventlog.common.artifacts import write
    from nl2eventlog.runtime import prepare_eeg
    from nl2eventlog.step1_understand.eeg_configuration import DbuConfig

    db, dd = tmp_path/'permits.sqlite', tmp_path/'dd.json'
    with closing(sqlite3.connect(db)) as connection, connection:
        connection.executescript('''
            CREATE TABLE permits(id INTEGER PRIMARY KEY, approved_at TEXT, possible_at TEXT, estimated_at TEXT);
            INSERT INTO permits VALUES (1,'2025-04-01 09:00:00','2025-04-01 09:30:00','2025-04-01 10:00:00');
        ''')
    write(dd, {'permits':{'description':'One row per permit.', 'columns':{
        'id':{'description':'Identifier of the permit.'},
        'approved_at':{'description':'Time when the permit was issued. NULL if not issued.','event_activity':'Permit issued'},
        'possible_at':{'description':'Time when the permit may have been authorized.','event_activity':'Permit authorized'},
        'estimated_at':{'description':'An estimate of permit completion time.','event_activity':'Permit completed'}}}})
    config = DbuConfig(repair=False,semantic_signatures=False,activity_semantic_review_budget=0)
    # All remaining candidates are settled or no reviews are enabled. The existing publisher
    # still rejects a fresh build with zero completed requests; inspect only the offline projection.
    from nl2eventlog.step1_understand.pipeline import build_evidence_graph
    from nl2eventlog.step1_understand.project_runtime_evidence_graph import to_runtime_graph
    with pytest.raises(RuntimeError, match='did not complete any LLM requests'):
        prepare_eeg(db,dd,build_client=ExampleClient(),config=config,cache=tmp_path/'cache')
    class PermitClient(ExampleClient):
        """Replay a qualified clock interpretation from the original source descriptions."""
        def create(self, **request):
            """PURPOSE: Exercise selective quoting. INPUT: Semantic request. OUTPUT: Fixture completion."""
            from types import SimpleNamespace
            import json
            if request['response_format']['json_schema']['name'] != 'column_activity_semantics':
                return super().create(**request)
            packet = json.loads(request['messages'][-1]['content'].split('\n', 1)[1].rsplit('\n', 1)[0])
            column = packet['timestamp_unit']['columns'][0]
            quote = ('Time when the permit was issued.' if column == 'approved_at'
                     else 'the permit may have been authorized')
            decision = dict(status='supported', activity_name='Permit issued', occurrence='supported',
                            time_role='business_occurrence', reason='The clock claims an occurrence.',
                            citations=[{'evidence_id': f'C:permits.{column}', 'quote': quote}])
            return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(
                content=json.dumps(decision)))], usage=None)

    live_config = DbuConfig(repair=False, semantic_signatures=False)
    graph = to_runtime_graph(build_evidence_graph(db, dd, live_config, PermitClient()), db)
    active = {tuple(ed['timestamp_columns']) for ed in graph['event_definitions']
              if ed['extraction_status']=='executable'}
    assert active == {('approved_at',)}
