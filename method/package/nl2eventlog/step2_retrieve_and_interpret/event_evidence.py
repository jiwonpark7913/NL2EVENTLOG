"""Prepare event and attribution evidence for the selected Case."""

from nl2eventlog.step2_retrieve_and_interpret.minimal_evidence import case_evidence


def event_payload(question, intent, case, evidence, scopes):
    """PURPOSE: Keep existing evidence and expose the one bound population scope explicitly.
    INPUT: Original request, saved or live Case and selected graph. OUTPUT: Normal Event Selection payload.
    """
    target, scope_id = case['case_et_id'], case['case_scope_id']
    scope = scopes[target][scope_id] if scope_id else None
    selected = next(item for item in evidence['cases'] if item['id']==target)
    payload={'original_request':question,'intent':intent,'case':case,'case_evidence':selected,
             'events':case_evidence(evidence,target)}
    payload['selected_case_scope'] = (
            {'id':scope_id,'role':scope['role'],'evidence':scope['evidence']} if scope else None
        )
    return payload


def attach_path_reviews(payload, graph, case_id):
    """PURPOSE: Deliver the already grounded review record without elevating it to an execution gate.
    INPUT: Exact selected-Case Event payload and semantic graph. OUTPUT: New Event payload with all offered paths.
    """
    definitions = {ed['id']: ed for ed in graph['event_definitions']}
    events = []
    for event in payload['events']:
        reviews = definitions[event['id']].get('entity_reviews', {}).get(case_id, {}).get('attribution_paths', {})
        paths = []
        for path in event['paths']:
            record = reviews.get(path['id'], {})
            status = record.get('status', 'unreviewed')
            review = {'status': status}
            review.update({key: record[key] for key in ('role', 'reason', 'citations') if key in record})
            paths.append({**path, 'relationship_review': review})
        events.append({**event, 'paths': paths})
    return {**payload, 'events': events}
