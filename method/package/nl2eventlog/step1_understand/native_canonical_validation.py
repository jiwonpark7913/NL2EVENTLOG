"""Independently check the final canonical EEG against source and joint Case assignments."""

from collections import defaultdict
from contextlib import closing
from itertools import combinations

from nl2eventlog.common.database_io import connect_readonly
from nl2eventlog.step1_understand.occurrence_uniqueness import (
    documented_clock_scope, include_scalar_clock_domains, occurrence_domains, summarize_sources,
)
from nl2eventlog.step2_retrieve_and_interpret.resolve_history_attribution import path_pairs, path_role, union_policy


PATH_STATES = {'valid','rule_confirmed_no_occurrences'}


def _joint_case_proofs(connection, graph):
    """PURPOSE: Measure actual composition of independently valid attribution paths within one Case notion.
    INPUT: Read-only source transaction and final runtime graph. OUTPUT: Exact pairwise compatibility and conflicts.
    A pairwise functional union is functional for arbitrary groups. Supported independent business roles remain distinct.
    """
    entities={e['id']:e for e in graph['entity_types']}
    groups=defaultdict(list)
    for path in graph['attribution_paths']:
        if path.get('validation_status') in PATH_STATES and path['to'] in entities:
            groups[path['event_definition_id'],path['to']].append(path)
    definitions={e['id']:e for e in graph['event_definitions']}
    proofs=[]
    validated_paths = 0
    for (event, target), paths in groups.items():
        maps={m['representation_id']:m for m in entities[target]['population']['maps']}
        paths=sorted(paths,key=lambda p:p['id'])
        assignments={}
        for path in paths:
            source=defaultdict(set)
            pairs=path_pairs(connection,path,maps)
            if len(pairs)!=path['case_map']['validation'].get('projected_pairs',0):
                raise ValueError(f"Final Case mapping differs from native path validation: {path['id']}")
            for occurrence,case in pairs:
                source[occurrence].add(case)
            assignments[path['id']]=source
            validated_paths+=1
        if len(paths)<2:
            continue
        compatible,conflicts=0,[]
        for left,right in combinations(paths,2):
            a,b=assignments[left['id']],assignments[right['id']]
            disagreement=sum(len(a[key]|b[key])>1 for key in a.keys() & b.keys())
            if disagreement:
                roles={(path_role(p).get('role') or '').casefold() for p in (left,right)}
                authority=union_policy(graph,definitions[event],entities[target],roles) if '' not in roles else None
                conflicts.append({'path_ids':[left['id'],right['id']], 'multiple_case_occurrences':disagreement,
                                  'documented_roles':sorted(roles-{''}),'multiple_case_authority':authority,
                                  'status':'documented_role_multiplicity' if authority else
                                      'role_selection_required' if len(roles- {''})>1 else 'unresolved_assignment'})
            else:
                compatible+=1
        proofs.append({'event_definition_id':event,'entity_type_id':target,'path_count':len(paths),
                       'compatible_path_pairs':compatible,'conflicting_path_pairs':conflicts,
                       'status':'nonfunctional_unqualified_union' if conflicts else 'verified_functional_union'})
    return validated_paths, proofs


def validate_final_canonical_graph(graph, database, prelink):
    """PURPOSE: Prove that native linking and projection did not alter canonical ownership.
    INPUT: Final EEG, source DB and pre-link proof. OUTPUT: Full-scan census and joint path validation receipts.
    """
    if any(ed.get('canonical_ownership_status')!='verified' for ed in graph['event_definitions']
           if ed.get('extraction_status')=='executable'):
        raise ValueError('Executable ED has no canonical ownership certificate')
    definitions,unsupported=occurrence_domains(graph['event_definitions'])
    domains=include_scalar_clock_domains(graph,definitions)
    before={(r['table'],tuple(r['source_key_columns']),r['timestamp_unit'],r['timestamp_column']):r
            for r in prelink['domains']}
    receipts=[]
    with closing(connect_readonly(database)) as connection:
        connection.execute('BEGIN')
        for domain,group in sorted(domains.items(),key=lambda item:repr(item[0])):
            valid,evidence=documented_clock_scope(domain,graph)
            final=summarize_sources(connection,domain,group,eligible=valid)
            prior=before.get(domain[:4],{})
            if final['pairs'] or (prior and final['counts']!=prior['after']) or (not prior and group):
                raise ValueError(f'Final canonical ownership differs from pre-link proof: {domain!r}')
            receipts.append({**prior,'table':domain[0],'timestamp_unit':domain[2],'timestamp_column':domain[3],
                             'validity':evidence,'after':final['counts'],'after_pairs':final['pairs'],
                             'status':prior.get('status',final['status'])})
        if unsupported:
            raise ValueError('Active canonical ownership contains unsupported occurrence coordinates')
        validated_paths,unions=_joint_case_proofs(connection,graph)
    return {'policy':prelink['policy'],'domains':receipts,'active_unsupported_ed_ids':unsupported,
            'unresolved_candidate_count':len(prelink['unresolved_candidates']),
            'validated_individual_paths':validated_paths,'joint_path_validation':unions,
            'all_verified_occurrences_owned':not any(r['after'].get('missing') for r in receipts)}
