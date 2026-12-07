"""Exercise the production role transport with synthetic, non-dataset instructions."""

from types import SimpleNamespace
import json

import pytest

from nl2eventlog.step2_retrieve_and_interpret.activity_case_evidence import case_mode
from nl2eventlog.step2_retrieve_and_interpret.execute_model_roles import call_role
from nl2eventlog.step2_retrieve_and_interpret.selector_choices import select_case, select_events


class CapturedReply:
    """SDK-shaped offline response with the exact issued wire request."""

    def __init__(self, reply):
        """PURPOSE: Set mock output. INPUT: JSON object. OUTPUT: Client and captured calls."""
        self.reply = reply
        self.chat = SimpleNamespace(completions=self)
        self.wire = []

    def create(self, **kwargs):
        """PURPOSE: Capture the provider request. INPUT: SDK arguments. OUTPUT: Scripted reply."""
        self.wire.append(kwargs)
        message = SimpleNamespace(content=json.dumps(self.reply), refusal=None)
        return SimpleNamespace(choices=[SimpleNamespace(message=message, finish_reason='stop')],
                               usage=SimpleNamespace(prompt_tokens=5, completion_tokens=2, total_tokens=7))


@pytest.mark.parametrize('mode,request_text', [
    ('explicit', 'For each private license, when did it first become legally valid?'),
    ('implicit', 'Reconstruct the full license application lifecycle for each application.'),
])
def test_activity_mode_is_separate_from_case_routing(mode, request_text):
    """PURPOSE: Check distinct activity and Case axes. INPUT: Paraphrased or inferred activity scope.
    OUTPUT: Bound enum, explicit Case route and operational criteria in the no-examples wire.
    """
    reply = {'objective': 'Review licenses', 'case_intent': 'License', 'activity_intent': request_text,
             'activity_mode': mode}
    client = CapturedReply(reply)
    intent, _ = call_role('minimal_intent', {'original_request': request_text}, client, 'gpt-4o-mini',
                          few_shot=False, payload_encoding='compact')
    system = client.wire[0]['messages'][0]['content']
    assert 'even without a matching EEG label' in system
    assert 'leaves the activity set to be inferred' in system
    assert intent['activity_mode'] == mode
    assert case_mode(request_text, intent)[0] == 'explicit'


def test_unmatched_grain_and_unoffered_handles_remain_unresolved():
    """PURPOSE: Check Case choice scope. INPUT: Attempt-grain roster and requested application grain.
    OUTPUT: Empty response stops and an unoffered handle is rejected under existing constraints.
    """
    intent = {'case_intent': 'Application'}
    cards = [{'id': 'attempt', 'name': 'Attempt', 'grain': 'One attempt per filing',
              'definition': 'Applications can be filed more than once.', 'populations': [], 'scopes': []}]
    client = CapturedReply({'choice': ''})
    result = select_case('The case unit is the application.', intent, cards, {'attempt': {}},
                         client, 'gpt-4o-mini', [])
    assert result['selection_status'] == 'insufficient_evidence'
    assert 'one requested business instance' in client.wire[0]['messages'][0]['content']
    with pytest.raises(ValueError, match='Unrecognized Case'):
        select_case('The case unit is the application.', intent, cards, {'attempt': {}},
                    CapturedReply({'choice': 'C8'}), 'gpt-4o-mini', [])


def test_scope_guidance_is_transmitted_without_examples():
    """PURPOSE: Verify scope instructions at the normal Event Selection entry point.
    INPUT: Whole and qualified routes for the same synthetic ED. OUTPUT: Exact handle binding and
    model-visible scope rule, with unknown handles rejected and no SQL produced by the role.
    """
    path = {'id': 'broad', 'relationship_review': {'status': 'unreviewed'}, 'role_evidence': {},
            'role': 'assessed permit', 'lineage': []}
    restricted = path | {'id': 'qualified', 'applicability': {'label': 'Renewal', 'citations': [
        {'quote': 'Renewal assessments are recorded with purpose R.'}]}}
    event = {'id': 'assessment', 'activity': 'Assessment', 'source_table': 'assessments', 'clock': 'assessed_at',
             'values': [], 'meaning': '', 'code_meaning': '', 'evidence': [], 'paths': [path, restricted]}
    payload = {'events': [event], 'original_request': 'Show when renewal permits were assessed.',
               'intent': {'activity_mode': 'explicit'}, 'selected_case_scope': None,
               'case_evidence': {'name': 'Permit', 'meaning': 'One permit', 'definition': 'Permit subject'}}
    client = CapturedReply({'choices': ['E2']})
    result = select_events(payload, client, 'gpt-4o-mini', [])
    assert result['events'] == [{'event_definition_id': 'assessment', 'path_id': 'qualified'}]
    assert 'A broader choice already includes its qualified subsets.' in client.wire[0]['messages'][0]['content']
    assert 'source_applicability' in client.wire[0]['messages'][1]['content']
    with pytest.raises(ValueError, match='Unrecognized Event'):
        select_events(payload, CapturedReply({'choices': ['E7']}), 'gpt-4o-mini', [])
