"""Verify the integrated development entry point without model inference."""

import json
from types import SimpleNamespace

import pytest

from examples.run import EXPLICIT, IMPLICIT, ExampleClient, ExampleEncoder, demo
from nl2eventlog.development_comparison import ModelResponses, VARIANTS, compare_request
from nl2eventlog.runtime import HAIKU, prepare_eeg, run
from nl2eventlog.step2_retrieve_and_interpret.revision import failure_type
from nl2eventlog.step2_retrieve_and_interpret.serialize_role_payloads import restore_payload
from nl2eventlog.step2_retrieve_and_interpret.top2 import has_unique_grouping


@pytest.fixture(scope='module')
def snapshot(tmp_path_factory):
    """PURPOSE: Prepare a shared public fixture. INPUT: Scratch path. OUTPUT: Source DB and authenticated snapshot."""
    directory = tmp_path_factory.mktemp('factorial')/'fixture'
    demo(directory)
    database = directory/'source.sqlite'
    return database, prepare_eeg(database, directory/'dictionary.json', snapshot=directory/'eeg')


class FactorialClient(ExampleClient):
    """Script exact role responses with two alternatives or a grounded Case abstention."""

    def __init__(self, *, alternate=True, abstain=False, conflict=False):
        """PURPOSE: Script distinct selection routes. INPUT: Alternative and abstention toggles. OUTPUT: Fixture provider."""
        super().__init__()
        self.alternate = alternate
        self.abstain = abstain
        self.conflict = conflict

    def create(self, **wire):
        """PURPOSE: Capture real role wires and choose fixture handles. INPUT: SDK request. OUTPUT: Structured completion."""
        params = wire['response_format']['json_schema']
        role = params['name']
        if role in {'minimal_intent', 'event_choices'}:
            reply = super().create(**wire)
            if role == 'minimal_intent' and self.abstain:
                message = reply.choices[0].message
                message.content = json.dumps(json.loads(message.content) | {'activity_mode': 'implicit'})
            return reply

        self.calls.append(wire)
        self.roles.append(role)
        content = wire['messages'][-1]['content']
        packet = json.loads(content.split('\n', 1)[1].rsplit('\n', 1)[0] if content.startswith('<runtime_data>') else content)
        if '$pool' in packet:
            packet = restore_payload(packet)
        if role == 'case_choice':
            depot = next(card for card in packet['cases'] if 'depot' in card['name'].lower())
            selected = '' if self.abstain else depot['choices'][0]['choice']
            reply = {'choice': selected}
            if 'candidates' in params['schema']['properties']:
                other = next(card for card in packet['cases'] if card is not depot)
                candidates = [selected, other['choices'][0]['choice']] if self.alternate else [selected]
                reply['candidates'] = [{'choice': handle, 'rationale': 'fixture'} for handle in candidates if selected]
        elif role == 'choose_ranked_case_events':
            options = packet['cases'][0]['events']
            assert len(packet['cases']) == 2
            assert all(candidate['events'] for candidate in packet['cases'])
            clock_roles = {'dispatched_at': 'sender', 'received_at': 'receiver'}
            reply = {'case_choice': 'K1', 'choices': [
                path['choice'] for event in options for path in event['choices']
                if ((self.conflict and path['role'] in clock_roles.values()) or
                    any(path['role'] == wanted and column in packet['event_definitions'][event['definition']]['clock']['columns']
                        for column, wanted in clock_roles.items()))]}
        elif role == 'interpretation_revision':
            case = packet.get('case') or next(card for card in packet['cases'] if 'depot' in card['name'].lower())
            roles = {'dispatched': 'sender', 'received': 'receiver'}
            reply = {'change_reason': 'documented depot grain',
                     'choices': [path['choice'] for event in case['events'] for path in event['choices']
                                 if path['role'] == roles.get(event['activity'].lower())]}
            if 'cases' in packet:
                reply['choice'] = case['choices'][0]['choice']
        else:
            raise AssertionError(role)
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps(reply), refusal=None),
                                                        finish_reason='stop')], usage=None)


@pytest.mark.parametrize('question, alternate', [(EXPLICIT, True), (IMPLICIT, False), (IMPLICIT, True)])
def test_v0_wire_parity_and_factorial(snapshot, question, alternate):
    """PURPOSE: Check V0 against the normal entry point and the shared factorial. INPUT: Explicit/implicit fixture."""
    database, eeg = snapshot
    expected = run(database, question, eeg=eeg, client=ExampleClient(), model=HAIKU, encoder=ExampleEncoder())
    provider = FactorialClient(alternate=alternate)
    responses = ModelResponses(eeg.identity, {'id': HAIKU, 'provider': 'script'}, provider.create)
    results = compare_request(database, question, eeg=eeg, model=HAIKU, responses=responses, encoder=ExampleEncoder())
    assert list(results) == list(VARIANTS)
    assert [call['prompt'] for call in results['V0']['calls']] == [call['prompt'] for call in expected['calls']]
    for result in results.values():
        assert result['outcome']['status'] == 'accepted'
        assert result['verification']['triggered'] == 0
        assert len(result['calls']) == 3
        for key in ('pi', 'sql', 'rows'):
            assert result['outcome'][key] == expected['outcome'][key]
    assert results['V4']['top2']['compared'] == (question == IMPLICIT and alternate)
    assert sum(call['status'] == 'completed' for call in responses.ledger) <= 5
    if results['V4']['top2']['compared']:
        binding = results['V4']['calls'][-1]['binding']
        baseline = results['V0']['calls'][-1]['binding']['choices']
        assert list(binding['K1'][1].values()) == list(baseline.values())
    else:
        assert results['V4']['calls'][-1]['prompt'] == results['V0']['calls'][-1]['prompt']
        assert results['V4']['transport'][-1]['status'] == 'reused'


def test_grounded_abstention_one_shot_and_replay(snapshot):
    """PURPOSE: Exercise real deterministic extraction after Case repair and verify exact SDK replay."""
    database, eeg = snapshot
    provider = FactorialClient(abstain=True)
    identity = {'id': HAIKU, 'provider': 'script'}
    responses = ModelResponses(eeg.identity, identity, provider.create)
    results = compare_request(database, IMPLICIT, eeg=eeg, model=HAIKU, responses=responses, encoder=ExampleEncoder())
    assert results['V0']['execution_status'] == 'unresolved'
    assert results['V2']['revision']['trigger_stage'] == 'structural_validation'
    assert results['V2']['revision']['applied']
    assert results['V2']['outcome']['status'] == 'accepted'
    assert results['V2']['outcome']['rows']
    assert len(results['V2']['revision']['transport']) == 1
    assert len(results['V7']['revision']['transport']) == 1
    replay = ModelResponses(eeg.identity, identity, saved=responses.saved)
    repeated = compare_request(database, IMPLICIT, eeg=eeg, model=HAIKU, responses=replay, encoder=ExampleEncoder())
    assert all(entry['status'] == 'reused' for entry in replay.ledger)
    assert repeated['V2']['outcome']['rows'] == results['V2']['outcome']['rows']
    changed = ModelResponses(eeg.identity, identity | {'effort': 'other'}, saved=responses.saved)
    pending = compare_request(database, IMPLICIT, eeg=eeg, model=HAIKU, responses=changed, encoder=ExampleEncoder())
    assert all(result['execution_status'] == 'not_run' for result in pending.values())


def test_grouping_and_revision_exclusions(snapshot):
    """PURPOSE: Verify explicit ambiguity and keep provisional and infrastructure failures outside Revision."""
    database, eeg = snapshot
    from nl2eventlog.step2_retrieve_and_interpret.catalog import load_catalog
    with eeg.index.open(database) as lookup:
        catalog, _ = load_catalog(lookup)
        assert has_unique_grouping('List dispatches per depot.', catalog, lookup)
        assert not has_unique_grouping('List dispatches per depot or transfer.', catalog, lookup)
        assert not has_unique_grouping('List dispatches for depot operations.', catalog, lookup)
    for reason, status, expected in (
        ('unresolved_event_candidate', 'unresolved', 'unverified_provisional_evidence'),
        ('database_snapshot_changed', 'infrastructure_failure', 'not_terminal_extraction_failure'),
        ('Unrecognized Event and attribution choice', 'extraction_failure', 'unoffered_selection_excluded'),
    ):
        assert failure_type({'outcome': {'reason': reason}, 'execution_status': status}) == expected


def test_dependency_conflict_revision_preserves_both_activities(snapshot):
    """PURPOSE: Exercise execution-triggered repair without dropping valid activities."""
    database, eeg = snapshot
    provider = FactorialClient(conflict=True)
    responses = ModelResponses(eeg.identity, {'id': HAIKU, 'provider': 'script'}, provider.create)
    results = compare_request(database, IMPLICIT, eeg=eeg, model=HAIKU, responses=responses, encoder=ExampleEncoder())
    assert results['V4']['outcome']['reason'] == 'conflicting_attribution_union'
    assert results['V7']['revision']['trigger_stage'] == 'dependency_binding'
    assert results['V7']['revision']['applied']
    assert results['V7']['outcome']['rows'] == results['V0']['outcome']['rows']
    assert provider.roles.count('interpretation_revision') == 1
