"""Construct canonical source ownership from documented clock and carrier evidence."""

from collections import Counter, defaultdict
from contextlib import closing
from copy import deepcopy
import json
import re

from nl2eventlog.common.carrier_values import carrier_key
from nl2eventlog.common.database_io import connect_readonly
from nl2eventlog.common.graph_identifiers import content_hash
from nl2eventlog.common.occurrence_conditions import occurrence_condition_issues
from nl2eventlog.common.schema_metadata import event_source_condition
from nl2eventlog.common.sql_identifiers import quote_identifier
from nl2eventlog.step1_understand.carrier_event_families import _retire_broad_definitions, _path_signature
from nl2eventlog.step1_understand.occurrence_uniqueness import (
    documented_clock_scope, include_scalar_clock_domains, occurrence_domains, source_projection, summarize_sources,
)
from nl2eventlog.step1_understand.resolve_activity_meanings import activity_label_issue


POLICY = 'canonical-source-ownership-v1'
VALID_PATH = {'valid', 'rule_confirmed_no_occurrences'}
NOMINAL_ACTION = {
    'submission': 'submitted', 'posting': 'posted', 'start': 'started',
    'completion': 'completed', 'acceptance': 'accepted', 'receipt': 'received',
    'dispatch': 'dispatched', 'approval': 'approved', 'reporting': 'reported',
}


def _documented_label(clock_text, meaning):
    """PURPOSE: Compose a cited clock action with a compatible public category.
    INPUT: Clock definition and code meaning. OUTPUT: Qualified display name or None.
    """
    head = re.split(r'[,.;]', clock_text, maxsplit=1)[0].strip()
    clock = re.fullmatch(r'(?:Actual\s+)?([\w -]+)\s+(' + '|'.join(NOMINAL_ACTION) + ')', head, re.I)
    if not clock:
        return None
    subject = clock[1].casefold().split()[-1]
    scope = re.split(r'\b(?:with |where |when |indicating )', meaning, maxsplit=1, flags=re.I)[0].strip()
    if not re.search(r'\b' + re.escape(subject) + r'\b', scope, re.I):
        return None
    label = scope[:1].upper() + scope[1:] + ' ' + NOMINAL_ACTION[clock[2].casefold()]
    return label if not activity_label_issue(label) else None


def _canonical_definition(broad, item, label, clock, qualifiers=()):
    """PURPOSE: Build one executable child for an evidenced category on the parent clock.
    INPUT: Broad ED, scoped carrier receipt, label, clock and optional documented qualifiers.
    OUTPUT: Standard runtime ED using the trusted selector contract.
    """
    field, value = item['carrier'], item['value']
    base = {'kind': 'equals', 'column': field, 'value': value}
    selector = {'kind':'and','conditions':[base,*qualifiers]} if qualifiers else base
    token = content_hash([broad['source_table'], broad['ts_id'], selector])
    eid = f"E:{broad['source_table']}:canonical:{token[:24]}@{broad['ts_id']}"
    eid_source = {"kind": "value", "table": broad['source_table'], "column": field, "value": value}
    activity = 'activity:' + content_hash([broad['source_table'], broad['ts_id'], selector, label.casefold()])
    semantics = {**broad['activity_semantics'], 'event_label': label,
                 'code_meaning': item['value_meaning'], 'original_label': label,
                 'method': POLICY, 'citations': item.get('value_citations') or []}
    ed = {**deepcopy(broad), 'id': eid, 'source_key': 'source:' + token,
          'source_kind': 'row_activity', 'activity_column': field, 'raw_values': [value],
          'activity_source': eid_source, 'alpha': {'kind':'value','column':field,'value':value,'name':label},
          'activity': label, 'activity_label': label, 'canonical_activity_id': activity,
          'activity_identity': activity, 'activity_label_source': POLICY, 'activity_semantics': semantics,
          'row_selection': selector, 'encoding_interpretation': 'row',
          'documented_source_conditions': [{'kind':'not_null','column':clock}, *qualifiers],
          'semantic_signature': {**broad.get('semantic_signature', {}), 'action':label,
                                 'description':label,'original_label':label},
          'conflict_relation_ids': [], 'concept_paths': [], 'event_entity_links': [],
          'object_association_ids': [], 'lifecycle_associations': [], 'entity_reviews': {},
          'occurrence_identity_rule_id': 'OID:' + token[:16],
          'physical_occurrence_discriminator': broad['physical_occurrence_discriminator'],
          'legacy_event_definition_ids': [],
          'alternative_labels': list(dict.fromkeys([broad['activity_label'], item.get('label') or item['value_meaning']]))}
    if 'pending_partition_broad_ids' in ed:
        ed.pop('pending_partition_broad_ids')
    return ed


def _recorded_qualifiers(connection, group, item, clock):
    """PURPOSE: Keep existing semantic qualifiers tied to a documented carrier value.
    INPUT: Validated siblings and public value evidence. OUTPUT: Rechecked selector bundles and labels.
    """
    bundles = {}
    for definition in group:
        terms = [term for term in definition.get('documented_source_conditions', ())
                 if not (term['kind']=='not_null' and term.get('column')==clock)]
        label = definition['activity_label']
        if (not terms or definition.get('activity_column')!=item['carrier']
                or list(map(carrier_key, definition.get('raw_values', ())))!=[carrier_key(item['value'])]
                or definition.get('activity_semantics', {}).get('status')!='supported'
                or not definition['activity_semantics'].get('citations') or activity_label_issue(label)):
            continue
        if not all(term['kind'] in {'equals', 'in', 'related_value'} for term in terms):
            continue
        if occurrence_condition_issues(connection, item['table'], {'kind':'and', 'conditions':terms}):
            continue
        bundles[content_hash([terms,label])] = terms,label
    return list(bundles.values())


def _read_memberships(connection, domain, group, candidates, *, contextual=(), require_complete=True):
    """PURPOSE: Prove coverage and exact selector relationships before rewiring any Case paths.
    INPUT: Original EDs and proposed canonical EDs on one known actual clock.
    OUTPUT: Per-owner source key sets or None if any original set cannot be preserved.
    """
    n = len(group)
    clock = quote_identifier(domain[3])
    statement = source_projection(domain, [*group, *candidates], within=f's0.{clock} IS NOT NULL')
    memberships = [set() for _ in range(n + len(candidates))]
    validity = set()
    for source, _valid, _timed, packed in connection.execute(statement):
        owners = [i for i in json.loads(packed) if i is not None]
        size = sum(i >= n for i in owners)
        if size>1 or (require_complete and size!=1) or source in validity:
            return None
        validity.add(source)
        for i in owners:
            memberships[i].add(source)
    if not validity or not all(memberships[n:]):
        return None
    if any(before & after and not after <= before
           for index, before in enumerate(memberships[:n]) if index not in contextual
           for after in memberships[n:]):
        return None
    return memberships[:n], memberships[n:]


def _plan(connection, domain, group, graph, diagnostics):
    """PURPOSE: Resolve one evidenced multi-view clock into a disjoint canonical family.
    INPUT: Read-only DB, grouped ED hypotheses and the public DD/matrix already gathered by Step 1.
    OUTPUT: Certified candidates and exact legacy source sets, or None with a recorded limit.
    """
    table, _key, unit, clock, discriminator = domain
    broad = [ed for ed in group if ed['source_kind']=='column_event' and not ed.get('documented_source_conditions')]
    carriers = {ed.get('activity_column') for ed in group if ed['source_kind']=='row_activity'}
    physical = {ed.get('physical_occurrence_discriminator') for ed in group}
    if len(broad)!=1 or not carriers or len(physical)!=1 or None in physical or discriminator:
        diagnostics['composition_reason'] = 'no_evidenced_shared_broad_clock'
        return None
    valid, evidence = documented_clock_scope(domain, graph)
    if not valid or valid=='0':
        diagnostics['composition_reason'] = 'independent_actual_clock_unverified'
        return None
    columns = graph.get('data_dictionary',{}).get('columns',())
    document = next((item for item in columns if item.get('id')==evidence['evidence']), {})
    if not document:
        return None
    sources = defaultdict(dict)
    for item in graph.get('carrier_timestamp_matrix',()):
        if (item.get('table')==table and item.get('ts_id')==unit and item.get('carrier') in carriers
                and item.get('timed_rows',0)>0 and item.get('value_semantics_status')=='supported'
                and item.get('value_citations') and item.get('value_meaning')
                and item.get('clock_role') in {'business_occurrence','effective_time'}):
            sources[item['carrier']][carrier_key(item['value'])]=item
    certified = []
    for column, items in sources.items():
        if len(items)<2:
            continue
        candidates = []
        for item in items.values():
            semantic_label = _documented_label(document['definition'], item['value_meaning'])
            if not semantic_label:
                break
            bundles = _recorded_qualifiers(connection,group,item,clock) or [((),semantic_label)]
            candidates.extend(_canonical_definition(broad[0],item,label,clock,terms)
                              for terms,label in bundles)
        else:
            labels = {ed['activity_label'].casefold() for ed in candidates}
            if len(labels)==len(candidates):
                proof = _read_memberships(connection, domain, group, candidates)
                if proof:
                    certified.append((column, candidates, proof))
    # Equal evidence from competing independent carrier partitions needs further semantic adjudication.
    if len(certified)!=1:
        diagnostics['composition_reason'] = 'documented_partition_not_unique_or_complete'
        return None
    carrier, candidates, proof = certified[0]
    diagnostics['composition_carrier'] = carrier
    return candidates, *proof


def _clone_path(path, ed, connection, source_keys, original):
    """PURPOSE: Restrict a verified old ET path to the certified owner’s typed source rows.
    INPUT: Existing path, replacement definition, read-only DB and matching legacy and child membership.
    OUTPUT: New path and the old source/Case multiset preserved under that restriction.
    """
    from nl2eventlog.step1_understand.validate_event_attribution_paths import _json_key
    from nl2eventlog.step3_execute.compile_event_log_sql import _condition
    from nl2eventlog.common.sql_identifiers import quote_identifier

    mapping = path['case_map']
    portion = Counter({pair:n for pair,n in original.items() if pair[0] in source_keys})
    if not portion:
        return None, portion
    key = _json_key('s0', mapping['source_event_key_columns'])
    condition = _condition({'source_condition':event_source_condition(ed)})
    sql = (f'SELECT saved.source_event_id,saved.case_id FROM ({mapping["map_sql"]}) saved '
           f'WHERE saved.source_event_id COLLATE BINARY IN '
           f'(SELECT {key} FROM {quote_identifier(ed["source_table"])} s0 WHERE ({condition}))')
    params = mapping.get('map_parameters', [])
    if Counter(connection.execute(sql, params)) != portion:
        raise ValueError('Case map differs after canonical source restriction')
    token = content_hash([ed['id'],_path_signature(path),path['validation_status'], sorted(portion.items())])[:24]
    new = {**deepcopy(path), 'id':'AP:'+token, 'event_definition_id':ed['id']}
    relationships = new.get('semantic_relationship') or {}
    if relationships.get('scope'):
        relationships['scope'].update(path=new['id'],event_definition=ed['id'])
    new['case_map'] = {**deepcopy(mapping),'id':'CM:'+token,'source_event_definition_id':ed['id'],'map_sql':sql,
                       'validation':{**mapping['validation'],'source_rows':len(source_keys),
                                     'matched_source_rows':len({source for source,_ in portion}),
                                     'projected_pairs':len(portion)}}
    return new, portion


def _rebind(connection, graph, old, new, source_sets):
    """PURPOSE: Certify every actionable legacy Path with no loss of Case/role evidence.
    INPUT: Old ED group, replacement candidates and exact member sets.
    OUTPUT: New maps, ED and path migrations, or None if any valid path cannot be certified.
    """
    original, target = source_sets
    old_sizes = {ed['id']:members for ed,members in zip(old,original,strict=True)}
    replace = {ed['id']:[candidate['id'] for candidate,keys in zip(new,target,strict=True) if keys & old_sizes[ed['id']]]
               for ed in old}
    paths = [p for p in graph.get('attribution_paths',()) if p['event_definition_id'] in old_sizes]
    routed, path_ids = {}, {}
    for path in paths:
        if path.get('validation_status') not in VALID_PATH:
            continue
        if (not path.get('case_map',{}).get('map_sql') or path.get('applicability')
                or path.get('base_path_id')):
            # Existing route applicability contains path-to-path references that must migrate as a verified unit.
            return None
        expected = Counter(connection.execute(path['case_map']['map_sql'],path['case_map'].get('map_parameters',())))
        combined, emitted = Counter(), []
        for candidate, keys in zip(new,target,strict=True):
            if candidate['id'] not in replace[path['event_definition_id']]:
                continue
            new_path, portion = _clone_path(path,candidate,connection,keys,expected)
            combined.update(portion)
            if new_path:
                routed.setdefault(new_path['id'],new_path)
                emitted.append(new_path['id'])
        if expected!=combined or not emitted:
            return None
        path_ids[path['id']]=emitted
    if not {p['event_definition_id'] for p in routed.values()} >= {ed['id'] for ed in new}:
        return None
    return list(routed.values()), replace, path_ids


def _seal(graph, old, new, rebound):
    """PURPOSE: Install a certified partition and preserve ET relationship evidence.
    INPUT: Graph, legacy/new EDs and validated paths. OUTPUT: Atomic Step 1 projection change.
    """
    paths, owners, path_ids = rebound
    old_ids = set(owners)
    broad_id = next(ed['id'] for ed in old if ed['source_kind']=='column_event')
    old_assoc = graph.get('event_entity_associations', [])
    old_links = graph.get('event_entity_links', [])
    # Capture original semantic metadata before the graph removes superseded executable references.
    def migrated(records):
        """PURPOSE: Remap one provenance collection. INPUT: Original ET–ED records. OUTPUT: Unique copied records."""
        output = {}
        for record in records:
            source = record.get('event_definition_id')
            for eid in owners.get(source, ()):
                path_refs = record.get('attribution_path_ids', ())
                mapped = {p for original in path_refs for p in path_ids.get(original, ())
                          if any(path['id']==p and path['event_definition_id']==eid for path in paths)}
                if path_refs and not mapped:
                    continue
                token = content_hash([record['id'],eid])[:24]
                clone = {**deepcopy(record),'id':record['id'].split(':',1)[0]+':'+token,'event_definition_id':eid}
                if path_refs:
                    clone['attribution_path_ids'] = sorted(mapped)
                output[clone['id']] = clone
        return list(output.values())
    associations, links = migrated(old_assoc), migrated(old_links)
    _retire_broad_definitions(graph,old_ids)
    graph.setdefault('retired_event_definitions',[]).extend(
        {**ed,'extraction_status':'retired','retirement_reason':POLICY} for ed in old)
    graph.setdefault('event_entity_associations', []).extend(associations)
    graph.setdefault('event_entity_links', []).extend(links)
    for ed in new:
        relevant = [a for a in associations if a['event_definition_id']==ed['id']]
        ed['lifecycle_associations'] = relevant
        ed['object_association_ids'] = [row['id'] for row in relevant]
        ed['event_entity_links'] = [row for row in links if row['event_definition_id']==ed['id']]
        ed['legacy_event_definition_ids'] = [original for original, replacements in owners.items()
                                             if ed['id'] in replacements and len(replacements)==1]
        ed['concept_paths'] = [p for p in paths if p['event_definition_id']==ed['id']]
    rules = graph.setdefault('occurrence_identity_rules',[])
    rules.extend({'id':ed['occurrence_identity_rule_id'],'event_definition_id':ed['id'],
                  'activity_instance_key_columns':ed['source_row_key'],'identity_status':'supported',
                  'event_occurrence_discriminator':{'kind':'timestamp_stage','ts_id':ed['ts_id']},
                  'physical_occurrence_discriminator':ed['physical_occurrence_discriminator'],
                  'policy':POLICY} for ed in new)
    graph['event_definitions'].extend(new)
    graph.setdefault('attribution_paths',[]).extend(paths)
    family = 'event_family:' + content_hash([broad_id,[ed['id'] for ed in new]])[:24]
    graph.setdefault('event_families',[]).append({
        'id':family,'label':next(ed['activity_label'] for ed in old if ed['id']==broad_id),
        'scope':'documented_canonical_occurrence_partition','broad_event_definition_id':broad_id,
        'member_event_definition_ids':[ed['id'] for ed in new],'source_table':new[0]['source_table'],
        'timestamp_column':new[0]['timestamp_columns'][0],'phase':None,'evidence_ids':[],
        'proof':'typed_source_cover_and_exact_et_case_map_conservation',
    })
    graph.setdefault('event_definition_migration',{}).update({
        eid:{'status':'replaced_by_family','family_id':family,'replacement_ids':ids}
        for eid,ids in owners.items()})
    graph.setdefault('canonical_path_migration',{}).update(path_ids)


def plan_before_attribution(database, bindings, timestamps, table_keys, key_profiles, dictionary, matrix):
    """PURPOSE: Prove prospective ownership before establishing ET–ED links.
    INPUT: Resolved native public hypotheses and key/clock evidence, with no Case or evaluation inputs.
    OUTPUT: Source-side certificates for the affected native domains. Role/Case maps are certified later.
    """
    from nl2eventlog.common.event_clock import scoped_event_clock
    from nl2eventlog.step1_understand.detect_and_normalize_timestamps import occurrence_time_policy
    from nl2eventlog.step1_understand.project_runtime_evidence_graph import project_event_definitions

    keys = {item['table']: item['pk'] for item in table_keys if item['pk']}
    valid_keys = {(item['table'],tuple(item['columns'])) for item in key_profiles if item.get('unique')}
    units = {item['ts_id']:item for item in timestamps}
    families = defaultdict(list)
    for row in bindings:
        families[row['table'],row['ts_id']].append(row)
    drafts = []
    for family in families.values():
        if not any(row['alpha']['kind']=='value' for row in family):
            continue
        for item in family:
            cols = keys.get(item['table'],[])
            semantic = item.get('activity_semantics') or {}
            clock = scoped_event_clock(item,units[item['ts_id']])
            pairing = item.get('timestamp_pairing', {})
            if ((item['table'],tuple(cols)) not in valid_keys or
                    semantic.get('status')!='supported' or semantic.get('occurrence_status')!='supported'
                    or not occurrence_time_policy(clock)['eligible'] or
                    (pairing and pairing.get('status') not in {'supported','supported_by_review'})):
                continue
            drafts.append({**item,'source_row_key':cols,'extraction_status':'executable'})
    data = {'bindings':drafts,'timestamps':timestamps}
    graph = {'data_dictionary':dictionary,'timestamp_units':timestamps,'carrier_timestamp_matrix':matrix}
    domains,_ = occurrence_domains(project_event_definitions(data))
    results = []
    with closing(connect_readonly(database)) as connection:
        for domain, group in domains.items():
            record = {'table':domain[0],'timestamp_unit':domain[2]}
            if proof := _plan(connection,domain,group,graph,record):
                candidates, originals, members = proof
                record.update(status='Exhaustively Verified',
                              proposed_ed_ids=[ed['id'] for ed in candidates],
                              proposed_owners=[{'id':ed['id'],'label':ed['activity_label'],
                                                'selector':ed['row_selection'],'rows':len(rows)}
                                               for ed, rows in zip(candidates,members,strict=True)],
                              occurrence_count=sum(map(len,members)))
            else:
                record['status'] = 'Unresolved'
            results.append(record)
    return results


def apply_canonical_ownership(graph, database):
    """PURPOSE: Certify and install contextual canonical EDs in the Step 1 runtime graph.
    INPUT: Validated public runtime projection plus SQLite. OUTPUT: Checked projection and unresolved proof receipts.
    """
    domains, unsupported = occurrence_domains(graph['event_definitions'])
    domains = include_scalar_clock_domains(graph, domains)
    graph['occurrence_ownership'] = {'policy':POLICY,'domains':[],'unsupported_ed_ids':unsupported}
    records = graph['occurrence_ownership']['domains']
    with closing(connect_readonly(database)) as conn:
        conn.execute('BEGIN')
        for domain, group in sorted(domains.items(),key=lambda item:repr(item[0])):
            valid, evidence = documented_clock_scope(domain, graph)
            before = summarize_sources(conn,domain,group,eligible=valid)
            row = {'table':domain[0],'source_key_columns':domain[1],'timestamp_unit':domain[2],
                   'timestamp_column':domain[3],'validity':evidence,'before':before['counts'],
                   'before_pairs':before['pairs'],'status':before['status']}
            records.append(row)
            if not before['pairs']:
                row['after']=row['before']
                continue
            plan = _plan(conn,domain,group,graph,row)
            if not plan:
                row['after']=row['before']
                continue
            candidates, legacy, stable = plan
            try:
                rebound = _rebind(conn, graph, group, candidates, (legacy,stable))
            except ValueError as issue:
                row['case_map_validation_error'] = str(issue)
                rebound = None
            if not rebound:
                row['composition_reason']='legacy_path_conservation_unproven'
                row['after']=row['before']
                continue
            after = summarize_sources(conn,domain,candidates,eligible=valid)
            if after['pairs'] or after['counts'].get('missing') or after['counts'].get('outside_validity'):
                raise ValueError('Canonical partition failed independent validation')
            _seal(graph,group,candidates,rebound)
            row.update(status=after['status'],after=after['counts'],after_pairs=after['pairs'],
                       validated_paths=len(rebound[2]),composition_reason='certified')
    graph['occurrence_ownership']['all_scanned_domains_unique'] = not any(
        row['status'] == 'Confirmed Conflict' for row in records)
    graph['occurrence_ownership']['all_valid_occurrences_owned'] = (
        not unsupported and all(not row['after'].get('missing') and not row['after'].get('unresolved')
                                for row in records))
    return graph
