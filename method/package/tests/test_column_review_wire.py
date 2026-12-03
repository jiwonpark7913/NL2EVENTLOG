"""The compact ED patch reuses the canonical evidence and physical validation."""

from jsonschema import Draft202012Validator

from nl2eventlog.step1_understand.column_review_wire import column_review_request, restore_column_patch


def test_column_patch_recovers_grounded_new_definition_and_keeps_unknown_refs_invalid():
    """PURPOSE: Resolve novel time-column ED proposals with exact evidence and physical IDs.
    INPUT: Public timestamp and two offered source spans. OUTPUT: Canonical patch and invalid unknown reference.
    """
    context = {'table': {'name':'items'}, 'uncertainties': [], 'direct_fk_neighbors': [],
               'representative_rows': [], 'timestamps': [{'ts_id':'TS:items.delivered', 'columns':['delivered']}],
               'current_interpretations': [], 'protected_definition_ids': [], 'protected_timestamp_ids': [],
               'evidence': [{'id':'C:items.delivered', 'column':'delivered',
                            'text':'Actual time of delivery. Empty for open items.'}]}
    request, schema, handles = column_review_request(context)
    assert 'TS:items.delivered' not in repr(request)
    wire = {'confidence':'high', 'operations':[{'operation':'add', 'definition': {
        'activity_name':'Delivery', 'timestamp_unit_id':'T1', 'event_kind':'business',
        'activity_citations':['S1'], 'time_citations':['S1']}}], 'time_role_revisions':[]}
    Draft202012Validator(schema).validate(wire)
    definition = restore_column_patch(wire, handles)['operations'][0]['definition']
    assert definition['kind'] == 'time_column' and definition['timestamp_unit_id'] == 'TS:items.delivered'
    assert definition['time_citations'] == [{'evidence_id':'C:items.delivered', 'quote':'Actual time of delivery.'}]
    wire['operations'][0]['definition']['time_citations'] = ['S9']
    definition = restore_column_patch(wire, handles)['operations'][0]['definition']
    assert definition['time_citations'] == [{'evidence_id':'<unoffered>', 'quote':''}]
