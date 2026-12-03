"""Expose the existing column ED decision contract through local handles."""

from copy import deepcopy

from nl2eventlog.step1_understand.evidence_spans import evidence_spans, resolve_spans
from nl2eventlog.step1_understand.validate_event_review_patches import response_schema


def column_review_request(context):
    """PURPOSE: Project table-local columns, clocks and editable EDs into the live review packet.
    INPUT: Complete canonical validation context. OUTPUT: Compact wire, schema, and reversible local handles.
    """
    statements = {row['id']: row for row in context['evidence']}
    spans = evidence_spans({key: row['text'] for key, row in statements.items()})
    clocks = {f'T{i}': unit['ts_id'] for i, unit in enumerate(context['timestamps'], 1)}
    definitions = {f'D{i}': row['id'] for i, row in enumerate(context['current_interpretations'], 1)}
    clock_handles = {value: key for key, value in clocks.items()}
    definition_handles = {value: key for key, value in definitions.items()}
    packet = {key: context[key] for key in ('table', 'uncertainties', 'direct_fk_neighbors', 'representative_rows')}
    packet['timestamps'] = [
        {'handle': clock_handles[unit['ts_id']], 'columns': unit['columns'], 'json_path': unit.get('json_path'),
         'role': unit.get('semantic_role'), 'status': unit.get('role_status')}
        for unit in context['timestamps']]
    packet['current_interpretations'] = [
        {**{k: row[k] for k in ('kind', 'column', 'value', 'activity_name', 'status')},
         'handle': definition_handles[row['id']], 'clock': clock_handles.get(row['timestamp_unit_id'])}
        for row in context['current_interpretations']]
    packet['protected_definitions'] = [definition_handles[key] for key in context['protected_definition_ids']]
    packet['protected_clocks'] = [clock_handles[key] for key in context['protected_timestamp_ids']]
    packet['evidence'] = {key: {'text': span['quote'], 'column': statements[span['evidence_id']].get('column')}
                          for key, span in spans.items()}
    schema = response_schema()
    operations = schema['properties']['operations']['items']['anyOf']
    for operation in operations:
        fields = operation['properties']
        if 'definition' in fields:
            column = deepcopy(fields['definition']['anyOf'][1])
            for key in ('kind', 'carrier_column_id', 'value'):
                del column['properties'][key]
                column['required'].remove(key)
            column['properties']['activity_citations'] = {'type': 'array', 'items': {'type': 'string'}}
            column['properties']['time_citations'] = {'type': 'array', 'items': {'type': 'string'}}
            fields['definition'] = column
        elif 'citations' in fields:
            fields['citations'] = {'type': 'array', 'items': {'type': 'string'}}
    revision = schema['properties']['time_role_revisions']['items']['properties']
    revision['citations'] = {'type': 'array', 'items': {'type': 'string'}}
    return packet, schema, (clocks, definitions, spans)


def restore_column_patch(value, handles):
    """PURPOSE: Resolve wire values for existing exact-evidence and atomic application checks.
    INPUT: Schema-valid response and local handle catalogs. OUTPUT: Canonical patch with unknown references rejected downstream.
    """
    clocks, definitions, spans = handles
    result = deepcopy(value)

    def restore(row, field, catalog):
        """PURPOSE: Map a supplied handle to its trusted source. INPUT: Row, key and catalog. OUTPUT: In-place bound value."""
        row[field] = catalog.get(row[field], '<unoffered>')

    def citations(row, field):
        """PURPOSE: Restore exact evidence or preserve a validation failure for an unknown handle.
        INPUT: Row and citation field. OUTPUT: In-place canonical citations.
        """
        refs = row[field]
        row[field] = resolve_spans(refs, spans, spans) or (
            [{'evidence_id': '<unoffered>', 'quote': ''}] if refs else [])

    for operation in result['operations']:
        if operation['operation'] != 'add':
            restore(operation, 'target_definition_id', definitions)
        if operation['operation'] == 'delete':
            citations(operation, 'citations')
            continue
        definition = operation['definition']
        definition.update(kind='time_column', carrier_column_id=None, value=None)
        restore(definition, 'timestamp_unit_id', clocks)
        citations(definition, 'activity_citations')
        citations(definition, 'time_citations')
    for row in result['time_role_revisions']:
        restore(row, 'timestamp_unit_id', clocks)
        citations(row, 'citations')
    return result
