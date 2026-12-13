"""Collect complete historical semantics and make bounded canonical naming batches."""

from collections import defaultdict
from copy import deepcopy
import json
import re

from nl2eventlog.common.graph_identifiers import content_hash


GENERIC = frozenset({
    'reported', 'created', 'completed', 'occurred', 'started', 'finished',
    'posted', 'updated', 'recorded', 'observed', 'received', 'accepted', 'issued',
})


def name_key(text):
    """PURPOSE: Identify repeated display text. INPUT: Human label or definition. OUTPUT: Normalized comparison key."""
    return ' '.join(re.findall(r'\w+', str(text or '').casefold()))


def historical_card(binding):
    """PURPOSE: Preserve all meaning fields from a candidate without transporting executable paths.
    INPUT: Native or projected pre-integration ED. OUTPUT: Historical semantic evidence with provenance.
    """
    semantics = binding.get('activity_semantics') or {}
    signature = binding.get('semantic_signature') or {}
    return {
        'candidate_id': binding['id'],
        'name': binding.get('activity_label') or binding.get('alpha', {}).get('name'),
        'description': signature.get('description') or binding.get('description'),
        'semantic_signature': deepcopy(signature),
        'candidate_code_meaning': semantics.get('code_meaning'),
        'candidate_event_meaning': semantics.get('event_label'),
        'meaning_card': deepcopy(binding.get('meaning_card')),
        'interpretation_status': semantics.get('status'),
        'occurrence_status': semantics.get('occurrence_status'),
        'method': semantics.get('method'),
        'citations': deepcopy(semantics.get('citations') or []),
        'prior_alternatives': deepcopy(semantics.get('alternatives') or []),
        'activity_source': deepcopy(binding.get('activity_source')),
        'old_aliases': deepcopy(binding.get('alternative_labels') or []),
    }


def _selector_columns(conditions):
    """PURPOSE: Extract relevant scoped columns and verified FK endpoints.
    INPUT: Existing source conditions. OUTPUT: Field names and related table names.
    """
    columns, tables = set(), set()
    for term in conditions:
        column = term.get('column')
        if column:
            columns.add(column)
        tables.update(join['right_table'] for join in term.get('joins', ()))
        more_columns, more_tables = _selector_columns(term.get('conditions', ()))
        columns.update(more_columns)
        tables.update(more_tables)
    return columns, tables


def naming_inputs(bindings, originals, timestamps, dictionary, schema, references):
    """PURPOSE: Build naming cards for eligible owners and their context from Step 1 evidence.
    INPUT: Verified canonical bindings, every original candidate, public schema/DD/FK metadata.
    OUTPUT: Target cards, comparison-only neighboring cards and deduplicated evidence.
    """
    original = {item['id']: historical_card(item) for item in originals}
    times = {(u.get('ts_id') or u.get('id')):u for u in timestamps}
    table_docs = {record['table']:record for record in dictionary.get('tables', ())}
    column_docs = {(record['table'],record['column']):record for record in dictionary.get('columns', ())}
    physical = {record['name']:record for record in schema}
    linked = defaultdict(list)
    for reference in references:
        if reference.get('kind') == 'declared' or reference.get('declared') is True:
            linked[reference.get('child_table')].append(reference)
    shared, targets, neighbors = {}, [], defaultdict(list)
    for binding in sorted(bindings, key=lambda item:item['id']):
        if binding.get('extraction_status')!='executable':
            continue
        eid = binding['id']
        table = binding.get('table') or binding['source_table']
        alpha = binding.get('alpha') or {}
        ts = times.get(binding.get('ts_id'), {})
        clock_columns = ts.get('columns') or binding.get('timestamp_columns', [])
        name = binding.get('activity_label') or alpha.get('name')
        neighbors[table].append({'ed_id':eid,'name':name,'clock_columns':clock_columns,
                                 'type_column':alpha.get('column'),'type_value':alpha.get('value')})
        description = (binding.get('semantic_signature') or {}).get('description')
        lineage = binding.get('canonical_source_ids') or []
        aliases = binding.get('alternative_labels') or []
        semantics = binding.get('activity_semantics') or {}
        clock_documented = any(
            (column_docs.get((table,column),{}).get('definition') or
             column_docs.get((table,column),{}).get('description'))
            for column in clock_columns)
        adequate_existing_meaning = (
            semantics.get('status')=='supported' and semantics.get('occurrence_status')=='supported'
            and clock_documented and len(name_key(name).split())>=2)
        lost_description = any(
            (card := original.get(key,{})).get('description')
            and name_key(card['description'])!=name_key(card.get('name'))
            for key in lineage) and (not description or name_key(description)==name_key(name))
        if not (len(lineage)>1 or aliases or name_key(name) in GENERIC or
                len(name_key(name).split())<2 or lost_description or
                ((not description or name_key(description)==name_key(name)) and not adequate_existing_meaning) or
                binding.get('activity_label_source')=='native-canonical-first-v1'):
            continue
        ancestors = [original[key] for key in sorted(set([*lineage,eid])) if key in original]
        # Historical names with no original record, including archived aliases, are diagnostic evidence.
        if not ancestors:
            ancestors = [historical_card(binding)]
        history = {}
        for candidate in ancestors:
            record = deepcopy(candidate)
            source = record['candidate_id']
            historical_id = 'history:'+content_hash([eid,source,record])[:20]
            history[historical_id] = record
            for alias in record['old_aliases']:
                if alias and name_key(alias)!=name_key(record['name']):
                    history['history:'+content_hash([eid,source,alias])[:20]] = {
                        'candidate_id':source,'name':alias,'interpretation_status':'unverified_alias'}
        for alias in aliases:
            if name_key(alias) not in {name_key(record['name']) for record in history.values()}:
                history['history:'+content_hash([eid,alias])[:20]]={'name':alias,'interpretation_status':'unverified_alias'}

        conditions = binding.get('documented_source_conditions') or []
        relevant, related = _selector_columns(conditions)
        relevant.update(clock_columns)
        relevant.update(binding.get('source_row_key') or ())
        if alpha.get('column'):
            relevant.add(alpha['column'])
        for record in history.values():
            source = record.get('activity_source') or {}
            if source.get('table')==table and source.get('column'):
                relevant.add(source['column'])
        binding_semantics = binding.get('activity_semantics') or {}
        evidence = {}
        for doc in [*(column_docs[(table,column)] for column in sorted(relevant)
                      if (table,column) in column_docs),
                    *(table_docs[t] for t in sorted({table,*related}) if t in table_docs)]:
            evidence[doc['id']] = {k:doc[k] for k in ('table','column','definition','description','row_grain',
                                                    'code_meanings','value_domain') if doc.get(k)}
        for ref in linked[table]:
            # Declared FK is physical context. It is not proof of a semantic subtype on every row.
            evidence[ref['id']]={'declared_relationship':{
                k:ref[k] for k in ('child_table','parent_table','columns') if k in ref}}
        evidence['schema:'+table] = {'table':table, 'columns':[
            {k:c[k] for k in ('name','declared_type','not_null') if k in c}
            for c in physical.get(table, {}).get('columns', [])],
            'primary_key':physical.get(table, {}).get('primary_key', binding.get('source_row_key', []))}
        for citation in binding_semantics.get('citations') or ():
            if isinstance(citation,dict) and (quote := citation.get('quote')):
                evidence['citation:'+content_hash(citation)[:20]] = {
                    'reference':citation.get('evidence_id'), 'quote':quote}
        occurrence = {'source_table':table,'typed_key_columns':binding.get('source_row_key'),
                      'timestamp':{k:ts[k] for k in ('ts_id','source','columns','json_path','semantic_role',
                                                     'time_role','role_status','role_evidence') if k in ts},
                      'scoped_clock':binding.get('occurrence_time_source'),
                      'documented_clock_pairing':binding.get('timestamp_pairing'),
                      'verified_occurrence_count':binding.get('canonical_verified_occurrence_count'),
                      'activity_column':alpha.get('column'),'activity_value':alpha.get('value'),
                      'verified_selector':binding.get('row_selection'),
                      'verified_additional_conditions':conditions,
                      'code_meaning':binding_semantics.get('code_meaning')}
        evidence['occurrence:'+eid] = occurrence
        shared.update(evidence)
        targets.append({'ed_id':eid,'table':table,'current_name':name,
                        'current_description':description,'original_candidates':history,
                        'evidence_ids':sorted(evidence),'clock_columns':clock_columns,
                        'type_column':alpha.get('column'),'type_value':alpha.get('value'),
                        'equivalent_source_ids':binding.get('canonical_equivalent_source_ids',[])})
    return targets, neighbors, shared


def batch_payload(cards, neighbors, evidence):
    """PURPOSE: Send shared evidence once and keep lifecycle comparison context.
    INPUT: Names to resolve, same-table clocks, and evidence pool. OUTPUT: Query-independent provider payload.
    """
    tables = {card['table'] for card in cards}
    targets = {card['ed_id'] for card in cards}
    context = []
    for table in sorted(tables):
        local = [card for card in cards if card['table']==table]
        carriers = {card['type_column'] for card in local}
        context.extend(row for row in neighbors[table] if row['ed_id'] not in targets and
                       row['type_column'] in carriers)
    ids = sorted({reference for card in cards for reference in card['evidence_ids']})
    # Comparison references stay attached to their specific verified peer.
    scoped_cards = []
    for card in cards:
        comparisons = {}
        for peer in cards:
            if (peer['ed_id']==card['ed_id'] or peer['table']!=card['table']
                    or not card['type_column'] or peer['type_column']!=card['type_column']):
                continue
            allowed = [key for key in peer['evidence_ids']
                       if key.startswith('citation:') or
                       (evidence[key].get('column') in peer['clock_columns']
                        and evidence[key].get('table')==peer['table'])]
            if allowed:
                comparisons[peer['ed_id']] = {'name':peer['current_name'], 'evidence_ids':allowed}
        scoped_cards.append({**card, 'comparison_evidence':comparisons})
    return {'events':scoped_cards, 'shared_evidence':{key:evidence[key] for key in ids},
            'neighboring_activities':context}


def group_targets(targets):
    """PURPOSE: Keep semantically neighboring lifecycle clocks together.
    INPUT: Deterministically sorted target cards. OUTPUT: Table-local units by typed activity code.
    """
    groups=defaultdict(list)
    for card in targets:
        key=(card['table'],card['type_column'] or '',
             json.dumps(card['type_value'], sort_keys=True, ensure_ascii=False))
        groups[key].append(card)
    return [(key[0],members) for key,members in sorted(groups.items())]
