"""Bind selector handles to offers from the current EEG request."""

from nl2eventlog.common.prompt_loader import load_prompt
from nl2eventlog.step2_retrieve_and_interpret.activity_case_evidence import case_payload
from nl2eventlog.step2_retrieve_and_interpret.execute_model_roles import call_role


def select_case(question, intent, catalog, scopes, client, model, audits, *, provisional=(), evidence=None, encoder=None, trace=None, rank_cases=False):
    """PURPOSE: Select one offered ET and population scope.
    INPUT: Request, preserved Intent and population-valid Case catalog.
    OUTPUT: Original Case/Scope selection contract with identifiers restored.
    """
    choices, cards = {}, []
    for card in catalog:
        entity = card['id']
        options = [{'id': '', 'role': 'Full population'},
                   *(option for option in card['scopes'] if option['id'] in scopes[entity])]
        offered = []
        for option in options:
            handle = f'C{len(choices) + 1}'
            choices[handle] = (entity, option['id'])
            offered.append({'choice': handle, 'scope': option['role'],
                            **({'evidence': option['evidence']} if option.get('evidence') else {})})
        cards.append({field: card[field] for field in ('name', 'grain', 'definition', 'populations')}
                     | {'choices': offered})
    payload = {'original_request': question, 'intent': intent, 'cases': cards}
    pending = {f'P{i}': item for i, item in enumerate(provisional, 1)}
    if pending:
        payload['provisional_cases'] = [{**{k: v for k, v in item.items() if k != 'id'}, 'choice': handle}
                                        for handle, item in pending.items()]
    appendix = ('A provisional Case handle identifies missing executable Case knowledge. '
                'Choose it if the required Case is provisional. The request then ends unresolved.'
                if pending else None)
    if evidence is not None:
        payload, audit = case_payload(payload, evidence, encoder)
        if trace is not None:
            trace.update(audit)
        if audit['applied']:
            guidance = load_prompt('step2_retrieve_and_interpret', 'implicit_case_guidance').rstrip('\n')
            appendix = '\n'.join(filter(None, (appendix, guidance)))
    if rank_cases:
        from nl2eventlog.step2_retrieve_and_interpret.top2 import rank_options
        selected, candidates = rank_options(payload, choices, catalog, pending, client, model, audits,
                                            call_role, appendix)
    else:
        result, _ = call_role('case_choice', payload, client, model, few_shot=False,
                              payload_encoding='compact', audit_sink=audits, system_appendix=appendix,
                              binding={'choices': choices, 'provisional': pending})
        selected, candidates = result['choice'], []
    if selected in pending:
        return {'selection_status': 'provisional', 'case_et_id': '', 'case_scope_id': '',
                'reason': 'unresolved_case_candidate', 'provisional_case': pending[selected]['id']}
    if selected and selected not in choices:
        raise ValueError('Unrecognized Case and scope choice')
    entity, scope = choices.get(selected, ('', ''))
    return {'selection_status': 'selected' if selected else 'insufficient_evidence',
            'case_et_id': entity, 'case_scope_id': scope,
            'reason': '' if selected else 'No offered Case and scope selected'} | (
                {'case_candidates': candidates} if rank_cases else {})


def render_events(payload, provisional=(), evidence=None, prefix=""):
    """PURPOSE: Select only offered Event Definition and attribution path pairs.
    INPUT: Bound Case and scope, original Intent and grounded event cards.
    OUTPUT: Model packet and exact issued-handle mappings.
    """
    choices, cards = {}, []
    evidence = {} if evidence is None else evidence

    def evidence_ref(text):
        """PURPOSE: Reuse one copy of each exact evidence statement.
        INPUT: Grounded EEG text. OUTPUT: Request-local reference, or None for missing text.
        """
        if not text:
            return None
        return evidence.setdefault(text, f'S{len(evidence) + 1}')

    for event in payload['events']:
        offered = []
        for path in event['paths']:
            handle = f'{prefix}E{len(choices) + 1}'
            choices[handle] = {'event_definition_id': event['id'], 'path_id': path['id']}
            review = path['relationship_review']
            role_evidence = {role: evidence_ref(text) for role, text in path['role_evidence'].items()}
            review_refs = list(dict.fromkeys(
                ref for item in review.get('citations', []) if isinstance(item, dict)
                if (ref := evidence_ref(item.get('quote') or item.get('text')))))
            applicability = path.get('applicability')
            scope = {'population': applicability['label'],
                     'evidence': [evidence_ref(c['quote']) for c in applicability['citations']]} if applicability else None
            offered.append({'choice': handle, 'role': path['role'], 'role_evidence': role_evidence,
                            'review_status': review['status'], 'review_role': review.get('role'),
                            'review_evidence': review_refs, 'lineage': path['lineage'],
                            **({'source_applicability': scope} if scope else {})})
        card = {field: event[field] for field in ('activity', 'source_table', 'clock', 'values')}
        for field in ('meaning', 'code_meaning'):
            if event[field] and event[field] not in card.values():
                card[field] = event[field]
        card['evidence'] = list(dict.fromkeys(evidence_ref(text) for text in event['evidence'] if text))
        cards.append({**card, 'choices': offered})
    case = payload['case_evidence']
    scope = payload['selected_case_scope']
    request = {'original_request': payload['original_request'], 'intent': payload['intent'],
               'case': {field: case[field] for field in ('name', 'meaning', 'definition')},
               'selected_case_scope': {'role': scope['role'], 'evidence': evidence_ref(scope['evidence'])}
               if scope else None, 'events': cards,
               'evidence_statements': {identifier: text for text, identifier in evidence.items()}}
    pending = {f'{prefix}P{i}': item for i, item in enumerate(provisional, 1)}
    if pending:
        request['provisional_events'] = [
            {**{k: v for k, v in item.items() if k not in ('id', 'literal_match', 'definition', 'event_definition_id')},
             'choice': handle, **({'evidence': evidence_ref(item['definition'])} if item.get('definition') else {})}
            for handle, item in pending.items()]
        request['evidence_statements'] = {identifier: text for text, identifier in evidence.items()}
    return request, choices, pending


def select_events(payload, client, model, audits, *, provisional=()):
    """PURPOSE: Select the fixed Case's Event Definition and attribution pairs.
    INPUT: Grounded Event payload and existing model-call context. OUTPUT: Canonical selection.
    """
    request, choices, pending = render_events(payload, provisional)
    result, _ = call_role('event_choices', request, client, model, few_shot=False,
                          payload_encoding='compact', audit_sink=audits,
                          binding={'case': payload.get('case'), 'choices': choices, 'provisional': pending},
                          system_appendix=('Provisional P handles identify missing executable knowledge. '
                                           'Include a P handle if the request requires that candidate. '
                                           'Any selected P handle ends the request unresolved.'
                                           if pending else None))
    return decode_events(result['choices'], choices, pending)


def decode_events(raw, choices, pending):
    """PURPOSE: Translate issued handles into binding IDs and preserve provisional stops.
    INPUT: Model handles and the selected Case's offer maps. OUTPUT: Canonical Event selection.
    """
    handles = list(dict.fromkeys(raw))
    if any(handle not in choices and handle not in pending for handle in handles):
        raise ValueError('Unrecognized Event and attribution choice')
    result = {'selection_status': 'selected' if handles else 'insufficient_evidence',
              'events': [choices[handle] for handle in handles if handle in choices],
              'reason': '' if handles else 'No offered Event and attribution selected'}
    provisional_ids = [pending[handle]['id'] for handle in handles if handle in pending]
    if provisional_ids:
        result.update(selection_status='provisional', provisional_events=provisional_ids,
                      reason='unresolved_event_candidate')
    return result
