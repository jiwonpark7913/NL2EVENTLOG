"""Bounded, Case-conditioned alternatives for the two existing selection calls."""

import re

from nl2eventlog.common.json_schema import record
from nl2eventlog.eeg.eeg_store import GROUPING
from nl2eventlog.step2_retrieve_and_interpret.activity_case_evidence import EXPLICIT_CASE
from nl2eventlog.step2_retrieve_and_interpret.catalog import load_case
from nl2eventlog.step2_retrieve_and_interpret.event_evidence import attach_path_reviews, event_payload
from nl2eventlog.step2_retrieve_and_interpret.provisional_evidence import provisional_events
from nl2eventlog.step2_retrieve_and_interpret.execute_model_roles import array, call_role, TEXT, PROMPT_FILES
from nl2eventlog.step2_retrieve_and_interpret.selector_choices import decode_events, render_events

CASE_GUIDANCE = (
    'Return choice as the primary handle and candidates as '
    'an ordered list starting with choice, with a brief rationale for each. When one grouping is clear, return only that entry. Offer at most two distinct '
    'real entities with a plausible grouping and the supported scope for each. Use at most one scope '
    'per entity. If provisional knowledge is necessary, use its handle as choice and leave candidates empty.'
)
EVENT_GUIDANCE = (
    'Return case_choice and choices. Each Case has its own attribution and provisional handles. '
    'Compare meaning for the original request, then analysis grain and population, then coverage of '
    'requested activities, then compatible roles and paths. Keep rank 1 on ties. The count of unrelated '
    'events is irrelevant. Select only handles from the chosen Case. Event definitions shared by Cases '
    'are listed once. Use empty choices if the request cannot be satisfied.'
)


def rank_options(payload, choices, catalog, pending, client, model, audits, dispatch, appendix):
    """PURPOSE: Rank at most two executable ETs in the existing Case call.
    INPUT: Case wire, issued handles and catalog. OUTPUT: Primary handle and validated rank receipts.
    """
    schema = record(choice=TEXT, candidates=array(record(choice=TEXT, rationale=TEXT)))
    reply, _ = dispatch('case_choice', payload, client, model, few_shot=False, payload_encoding='compact',
                        audit_sink=audits, schema=schema,
                        binding={'choices': choices, 'provisional': pending},
                        system_appendix='\n'.join(filter(None, (appendix, CASE_GUIDANCE))))
    selected, rows = reply['choice'], reply['candidates']
    if not selected or selected in pending:
        if rows:
            raise ValueError('ranked_cases_without_executable_primary')
        return selected, []
    if selected not in choices or len(rows) > 2 or (rows and rows[0]['choice'] != selected):
        raise ValueError('invalid_primary_ranked_case')
    catalog_by_id = {card['id']: card for card in catalog}
    candidates, seen = [], set()
    for row in rows or [{'choice': selected, 'rationale': ''}]:
        handle = row['choice']
        if handle not in choices:
            continue
        entity, scope = choices[handle]
        if entity in seen:
            continue
        seen.add(entity)
        card = catalog_by_id[entity]
        candidates.append({'case_et_id': entity, 'case_scope_id': scope, 'rank': len(candidates) + 1,
                           'description': card['definition'] or card['grain'],
                           'rationale': row['rationale'][:400]})
    return selected, candidates


def has_unique_grouping(question, catalog, lookup):
    """PURPOSE: Preserve the existing Case call for a documented, unambiguous grouping.
    INPUT: Original request and frozen EEG catalog. OUTPUT: Whether one ET is literally named.
    """
    grouping = list(GROUPING.finditer(question))
    instructions = list(EXPLICIT_CASE.finditer(question))
    if len(grouping) + len(instructions) != 1:
        return False
    clause = grouping[0].group(1) if grouping else re.split(r'[,.;?!]', question[instructions[0].end():], 1)[0]
    if re.search(r'\b(?:and|or|versus|vs|either)\b|/', clause, re.I):
        return False
    tokens = r'[^\W_]+'
    clause = re.findall(tokens, clause.casefold())
    entities = lookup.records('entity_types', values=[card['id'] for card in catalog])
    aliases = {row['id']: row.get('lexical_aliases') or [] for row in entities}
    found = set()
    for card in catalog:
        for label in [card['name'], *aliases.get(card['id'], [])]:
            phrase = re.findall(tokens, str(label or '').casefold())
            if phrase and (clause == phrase or clause[:-1] == phrase[:-1] and clause
                           and clause[-1] + 's' == phrase[-1]):
                found.add(card['id'])
    return len(found) == 1


def select_across_cases(lookup, question, intent, candidates, client, model, audits):
    """PURPOSE: Compare both ranked Cases in one Event selection call.
    INPUT: Frozen indexed EEG and ranked Cases. OUTPUT: Exactly one canonical Case and its bound offers.
    """
    cases, offers, definitions, statements = [], {}, {}, {}
    for candidate in candidates:
        entity = candidate['case_et_id']
        case = {key: candidate[key] for key in ('case_et_id', 'case_scope_id')}
        projection, evidence, scopes, retrieval = load_case(lookup, entity)
        payload = attach_path_reviews(event_payload(question, intent, case, evidence, scopes), projection, entity)
        provisional = provisional_events(lookup, projection, entity, question)
        handle = f"K{candidate['rank']}"
        wire, pairs, pending = render_events(payload, provisional, statements, prefix=handle)
        paths = []
        for event, rendered in zip(payload['events'], wire['events'], strict=True):
            card = {field: value for field, value in rendered.items() if field != 'choices'}
            # Identical ED and grounded semantic cards share one definition. Roles remain Case-local.
            key = (event['id'], repr(card))
            identifier, _ = definitions.setdefault(key, (f'D{len(definitions) + 1}', card))
            paths.append({'definition': identifier, 'choices': rendered['choices']})
        cases.append({'case_choice': handle, 'rank': candidate['rank'], 'case': wire['case'],
                      'scope': wire['selected_case_scope'], 'events': paths,
                      'provisional_events': wire.get('provisional_events', [])})
        offers[handle] = (case, pairs, pending, (projection, evidence, scopes, retrieval), payload, provisional)
    packet = {'original_request': question, 'intent': intent, 'cases': cases,
              'event_definitions': {identifier: card for identifier, card in definitions.values()},
              'evidence_statements': {identifier: text for text, identifier in statements.items()}}
    from nl2eventlog.step2_retrieve_and_interpret.representation import clone

    dispatch = clone(call_role, PROMPT_FILES=PROMPT_FILES | {'choose_ranked_case_events': 'choose_ranked_case_events'})
    reply, _ = dispatch('choose_ranked_case_events', packet, client, model, few_shot=False, payload_encoding='compact',
                         audit_sink=audits, schema=record(case_choice=TEXT, choices=array(TEXT)),
                         system_appendix=EVENT_GUIDANCE,
                         binding={key: (offer[0], offer[1], offer[2]) for key, offer in offers.items()})
    handle = reply['case_choice']
    if handle not in offers:
        raise ValueError('unrecognized_ranked_case_choice')
    case, pairs, pending, dependencies, payload, provisional = offers[handle]
    return (case | {'selection_status': 'selected', 'reason': ''},
            decode_events(reply['choices'], pairs, pending), dependencies, payload, provisional)
