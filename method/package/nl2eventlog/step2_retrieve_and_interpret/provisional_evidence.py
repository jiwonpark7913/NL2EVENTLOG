"""Request-scoped discovery of unresolved facts from the existing EEG index."""

import re

from nl2eventlog.common.event_clock import NON_OCCURRENCE_ROLES

COMMON = {'case', 'each', 'event', 'every', 'extract', 'for', 'log', 'process', 'record',
          'show', 'the', 'when', 'with', 'from', 'and', 'recorded'}


def _matches_literal(record, text):
    """PURPOSE: Recognize an explicitly named code for provisional-card ordering.
    INPUT: Unresolved candidate and text. OUTPUT: Whether a literal code match exists.
    """
    value = re.escape(str(record["value"]))
    column = re.escape(record["carrier"])
    literal = r"(?<!\w)[`'\"]?" + value + r"[`'\"]?(?![\w-])"
    match = re.search(r"(?<!\w)[`\"]?(?i:" + column + r")[`\"]?\s*=\s*" + literal, text)
    if not match:
        match = re.search(r"\b(?i:code)\s+" + literal + r"|" + literal + r"\s*코드", text)
    return bool(match)


def terms(text):
    """PURPOSE: Find meaningful request or DD words. INPUT: Public text. OUTPUT: Comparable word stems."""
    return {word.removesuffix('s') for word in re.findall(r'[^\W_]+', text.casefold())
            if len(word) > 2 and word not in COMMON}


def ordered_candidates(records, question):
    """PURPOSE: Present structurally eligible candidates with the strongest cues first.
    INPUT: Candidate cards and original request. OUTPUT: Every card in deterministic presentation order.
    """
    target = terms(question)
    return sorted(records, key=lambda row: (
        not row.get('literal_match', False),
        -len(target & terms(row['label'] + ' ' + row.get('definition', ''))),
        row['id'],
    ))


def provisional_cases(lookup, case_intent):
    """PURPOSE: Find unresolved Case descriptions without treating a physical key as a Case.
    INPUT: Index and current Case intent. OUTPUT: All eligible provisional Case cards.
    """
    records = lookup.records('identification_targets', axis='status', values={'uncertain', 'unresolved'})
    result = []
    for target in records:
        source = target['source']
        if not source.get('columns') or target.get('representation_role') in {'reference', 'storage_record'}:
            continue
        result.append({'id': target['id'], 'kind': 'case', 'label': target.get('business_meaning') or source['table'],
                       'definition': target.get('table_definition', ''), 'source_table': source['table'],
                       'missing': 'validated Case population and identity'})
    return ordered_candidates(result, case_intent)


def provisional_events(lookup, projection, target, question):
    """PURPOSE: Offer unresolved source, clock and attribution facts for a selected Case.
    INPUT: Selected Case projection and request. OUTPUT: Scoped unresolved cards with their blockers.
    """
    tables = set(projection['index_scope']['table_names'])
    definitions = {row['id']: row for row in projection['event_definitions']}
    candidates = []
    for row in lookup.records('unresolved_pairs', axis='table', values=tables):
        if row.get('clock_role') in NON_OCCURRENCE_ROLES or row['candidate_id'] in definitions:
            continue
        texts = [e['quote'] for e in row.get('public_evidence', []) if e.get('quote')]
        candidates.append({'id': row['candidate_id'], 'kind': 'carrier_pair',
                           'label': row.get('value_meaning') or f"{row['carrier']} {row['value']}",
                           'definition': ' '.join(dict.fromkeys(texts)), 'source_table': row['table'],
                           'clock': row['clock'], 'carrier': row['carrier'], 'value': row['value'],
                           'literal_match': _matches_literal(row, question),
                           'missing': row.get('reason', 'value_clock_meaning')})
    for row in lookup.records('unconfirmed_carriers', axis='table', values=tables):
        column = row['column_id'].rsplit('.', 1)[-1]
        candidates.append({'id': row['column_id'], 'kind': 'carrier', 'label': column, 'source_table': row['table'],
                           'observed_values': row['sample_values'], 'missing': 'carrier and occurrence interpretation',
                           'literal_match': bool(terms(column) & terms(question))})
    related = lookup.records('event_definitions', axis='table', values=tables, include_execution=False)
    unresolved = {**{row['id']: row for row in related if row.get('extraction_status') == 'unresolved'},
                  **definitions}
    for row in unresolved.values():
        if row.get('extraction_status') != 'unresolved':
            continue
        clocks = row.get('timestamp_candidates', [])
        if clocks and all(c.get('semantic_role') in NON_OCCURRENCE_ROLES for c in clocks):
            continue
        candidates.append({'id': row['id'], 'kind': 'event', 'label': row['activity_label'],
                           'source_table': row['source_table'], 'clock': row['timestamp_columns'],
                           'missing': row.get('unresolved_reasons') or ['occurrence contract']})
    for path in projection['attribution_paths']:
        if path['to'] == target and path.get('validation_status') in {'ambiguous', 'unresolved'}:
            row = definitions[path['event_definition_id']]
            candidates.append({'id': path['id'], 'kind': 'attribution', 'label': row['activity_label'],
                               'source_table': row['source_table'], 'missing': 'unique functional Case assignment',
                               'event_definition_id': row['id']})
    return ordered_candidates(candidates, question)
