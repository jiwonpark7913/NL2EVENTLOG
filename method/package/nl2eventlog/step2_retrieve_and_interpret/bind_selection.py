"""Bind selected Event Definition and attribution identifiers."""

from collections import defaultdict
from nl2eventlog.step2_retrieve_and_interpret.minimal_evidence import case_evidence


def structural_view(evidence, scopes, plan, activity_mode):
    """PURPOSE: Resolve the model's claimed IDs against the same retrieved evidence.
    INPUT: Immutable evidence, declared scope options and proposed PI. OUTPUT: Fixed view or concrete structural issues.
    """
    if plan['selection_status'] == 'insufficient_evidence':
        return None, [{'kind': 'model_reported_insufficient_evidence', 'reason': plan['reason']}]
    case = plan['case_et_id']
    scope_id = plan['case_scope_id']
    if case not in scopes:
        return None, [{'kind': 'unavailable_case', 'id': case}]
    if scope_id and scope_id not in scopes[case]:
        return None, [{'kind': 'unavailable_population_scope', 'id': scope_id}]
    offered = {(row['id'], path['id']): path for row in case_evidence(evidence, case) for path in row['paths']}
    selected = defaultdict(set)
    issues = []
    for event in plan['events']:
        identifier, path = event['event_definition_id'], event['path_id']
        if (identifier, path) not in offered:
            issues.append({'kind': 'unavailable_event_attribution', 'event': identifier, 'path': path})
        else:
            selected[identifier].add(path)
    for event_id, paths in selected.items():
        for identifier in sorted(paths):
            scope = offered[event_id, identifier].get('applicability')
            if scope and scope['base_path_id'] in paths:
                issues.append({'kind': 'overlapping_attribution_applicability', 'event': event_id,
                               'path': identifier, 'base_path': scope['base_path_id']})
    if not plan['events']:
        issues.append({'kind': 'empty_event_selection'})
    if issues:
        return None, issues
    paths = {identifier: sorted(ids) for identifier, ids in sorted(selected.items())}
    info = {'case_notion_et_id': case, 'case_scope': scopes[case].get(scope_id),
            'request_mode': activity_mode, 'selected_event_definition_ids': sorted(paths),
            'verified_attribution_paths': paths}
    return {'target_ot_id': case, 'event_definitions': sorted(paths), 'activity_scope': activity_mode,
            'process_information': info}, []
