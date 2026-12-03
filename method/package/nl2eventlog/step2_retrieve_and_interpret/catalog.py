"""Graph lookup for the Case inventory and selected Case."""
from nl2eventlog.common.graph_identifiers import content_hash
from nl2eventlog.common.runtime_input_contract import validate_runtime_graph
from nl2eventlog.step2_retrieve_and_interpret.minimal_evidence import make_evidence

INVENTORY = ('entity_types', 'event_definitions', 'attribution_paths', 'event_families')


def load_catalog(lookup):
    """PURPOSE: Offer every population-valid Case before event expansion.
    INPUT: One immutable EEG lookup. OUTPUT: Compact model cards and full documented scope bindings.
    """
    projection = lookup.case_graph(event_ids=set(), case_catalog=True)
    validate_runtime_graph(projection)
    evidence, scopes = make_evidence(projection)
    entities = {entity['id']: entity for entity in projection['entity_types']}
    cards = [{
        'id': card['id'], 'name': card['name'],
        'grain': entities[card['id']].get('instance_granularity') or card['meaning'],
        'definition': card['definition'],
        'populations': card['populations'], 'scopes': card['scopes'],
    } for card in evidence['cases']]
    return cards, scopes

def load_case(lookup, case_id):
    """PURPOSE: Retrieve event and attribution facts for a selected Case using indexed links.
    INPUT: Open EEG lookup and ID from the catalog. OUTPUT: Scoped executable graph, model evidence and receipt.
    """
    projection = lookup.case_graph([case_id], include_peers=True, for_pi=True)
    validate_runtime_graph(projection)
    evidence, scopes = make_evidence(projection)
    inventory = {axis: sorted(row['id'] for row in projection.get(axis, [])) for axis in INVENTORY}
    receipt = {'inventory_sha256': content_hash(inventory), 'inventory': inventory, 'evidence': evidence}
    return projection, evidence, scopes, receipt
