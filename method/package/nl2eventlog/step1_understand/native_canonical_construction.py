"""Construct native event owners before enumerating attribution paths."""

from collections import defaultdict
from contextlib import closing
from copy import deepcopy
import re

from nl2eventlog.common.carrier_values import carrier_key
from nl2eventlog.common.database_io import connect_readonly
from nl2eventlog.common.graph_identifiers import content_hash
from nl2eventlog.common.event_clock import documented_represented_clock
from nl2eventlog.step1_understand.canonical_event_ownership import (
    NOMINAL_ACTION, _canonical_definition, _documented_label, _read_memberships, _recorded_qualifiers,
)
from nl2eventlog.step1_understand.occurrence_uniqueness import (
    documented_clock_scope, include_scalar_clock_domains, occurrence_domains, structural_pairs, summarize_sources,
)
from nl2eventlog.step1_understand.resolve_activity_meanings import (
    ACTION_NOUNS, activity_label_issue, deterministic_meanings,
)


POLICY = 'native-canonical-first-v1'
SEMANTIC_VERSION = 'entity-scoped-event-inventory-v8-native-canonical-first'
_CONTEXT = re.compile(r'\b(?:not an additional activity(?: code)?|stored final (?:disposition|result)|'
                      r'(?:not|rather than) (?:a |an )?physical (?:action|event|operation))\b', re.I)


def _clock_label(document):
    """PURPOSE: Lift one explicitly documented source action into a stable label.
    INPUT: Independently validated clock's public DD record. OUTPUT: Label or None if the prose is insufficient.
    """
    if explicit := document.get('event_activity'):
        return explicit if not activity_label_issue(explicit) else None
    quote = document.get('definition', '').strip()
    if documented_represented_clock(quote):
        return None
    text = re.split(r'[.;]|,\s*not\b', quote, maxsplit=1)[0].strip()
    if re.match(r'(?i)^actual\s+', text):
        text = re.sub(r'(?i)^actual\s+', '', text)
        text = re.sub(r'(?i)\brecording time$', 'recorded', text)
    elif re.match(r'(?i)^when\s+.+\b(?:was|were)\s+[\w-]+$', text):
        text = re.sub(r'(?i)^when\s+(?:the\s+)?', '', text)
        text = re.sub(r'(?i)\s+(?:was|were)\s+', ' ', text)
    else:
        return None
    if not text or not re.search(r'[A-Za-z]', text) or len(text.split()) > 12:
        return None
    words = text.split()
    actions = {**ACTION_NOUNS, **NOMINAL_ACTION, 'verification':'verified'}
    if len(words) > 1 and words[-1].casefold() in actions:
        words[-1] = actions[words[-1].casefold()]
    label = ' '.join(words)
    label = label[:1].upper() + label[1:]
    return label if not activity_label_issue(label) else None


def _value_authority(item, column):
    """PURPOSE: Distinguish explicit activity code meaning from an observed correlated value.
    INPUT: Saved interpreted carrier value and public DD column. OUTPUT: Citable evidence or empty.
    """
    evidence = item.get('value_citations') or item.get('citations') or [
        row for row in item.get('value_evidence', ()) if row.get('kind')=='verified_code_table_row']
    if evidence:
        return evidence
    meaning = deterministic_meanings(column,item['value'])
    return [{'evidence_id':candidate['evidence']['id'],'quote':candidate['evidence']['text']}
            for candidate in meaning['candidates']
            if candidate['meaning'].casefold().strip()==item['value_meaning'].casefold().strip()]


def _integrated_label(clock, carrier, item, original):
    """PURPOSE: Combine the role of the clock and an evidenced activity code.
    INPUT: Public clock and carrier DD, resolved carrier value and any native sibling. OUTPUT: Meaning or None.
    """
    clock_text = clock.get('definition','')
    carrier_text = carrier.get('definition','')
    meaning = item['value_meaning']
    if _CONTEXT.search(carrier_text):
        return None
    # A separate recorded posting/submission is an action on the artifact described by the code.
    if re.search(r'\b(?:posting|submission)\b',clock_text,re.I):
        artifact = re.search(r'\b(report|message|request|document)\b', carrier_text,re.I)
        action = re.search(r'\b(posting|submission)\b',clock_text,re.I)
        if artifact and re.search(r'\b'+artifact[0]+r'\b', meaning,re.I):
            subject = re.split(r'\bwith\b',meaning,maxsplit=1,flags=re.I)[0].strip()
            return subject[:1].upper()+subject[1:]+' '+NOMINAL_ACTION[action[0].casefold()]
    explicit = _documented_label(clock_text, meaning)
    if explicit:
        return explicit
    # Use independently interpreted code-to-clock bindings. A rejected or untimed pair is never a newer meaning.
    if original and original.get('activity_semantics',{}).get('method') in {
        'documented_carrier_clock','evidence_grounded_llm','evidence_grounded_llm_row',
        'canonical-source-ownership-v1',POLICY,
    }:
        label = original['activity_label']
        return label if not activity_label_issue(label) else None
    if item.get('reason') in {'documented_carrier_clock','documented_code_and_clock'}:
        label = item.get('label')
        return label if not activity_label_issue(label) else None
    return None


def _partitions(connection, domain, sources, broad, group, graph, docs):
    """PURPOSE: Prove cited semantic partitions over the complete source occurrence universe.
    INPUT: One physical clock and all observed hypotheses. OUTPUT: Candidate partitions with exact old ownership sets.
    """
    table, _, unit, clock, discriminator = domain
    valid,evidence = documented_clock_scope(domain, graph)
    if not valid or valid=='0' or discriminator:
        return {}
    clock_doc = docs[table,clock]
    broad = {**broad,'physical_occurrence_discriminator':
             broad.get('physical_occurrence_discriminator') or 'row_event:'+unit}
    native_rows = {(ed.get('activity_column'),carrier_key(ed['raw_values'][0])):ed for ed in group
                   if ed['source_kind']=='row_activity' and len(ed.get('raw_values',()))==1}
    by_carrier = defaultdict(dict)
    for item in sources:
        by_carrier[item['carrier']][carrier_key(item['value'])] = item
    for (column,key),original in native_rows.items():
        meaning=original.get('activity_semantics',{})
        if (key not in by_carrier[column] and meaning.get('status')=='supported'
                and meaning.get('occurrence_status')=='supported' and meaning.get('code_meaning')
                and (meaning.get('citations') or any(r.get('kind')=='verified_code_table_row'
                                                    for r in meaning.get('evidence',())))):
            by_carrier[column][key]={'table':table,'carrier':column,'value':original['raw_values'][0],
                'value_meaning':meaning['code_meaning'],'value_citations':meaning.get('citations'),
                'value_evidence':meaning.get('evidence',[])}
    contextual={i for i, ed in enumerate(group) if _CONTEXT.search(
        docs.get((table,ed.get('activity_column')),{}).get('definition',''))}
    result = {}
    for column, items in by_carrier.items():
        doc = docs.get((table,column),{})
        if not doc or _CONTEXT.search(doc.get('definition','')):
            continue
        candidates = []
        for key, item in items.items():
            original = native_rows.get((column,key))
            evidence = (original or {}).get('activity_semantics',{})
            citations = _value_authority(item,doc) or evidence.get('citations')
            if not citations:
                break
            label = _integrated_label(clock_doc,doc,item,original)
            if not label:
                break
            bundles = _recorded_qualifiers(connection,group,item,clock) or [((),label)]
            for terms,name in bundles:
                ed = _canonical_definition(broad,{**item,'value_citations':citations},name,clock,terms)
                independent = (original or {}).get('semantic_signature',{}).get('description')
                if original:
                    ed['activity_semantics']['evidence'] = original['activity_semantics'].get('evidence', [])
                if (independent and original['activity_label'].casefold()==name.casefold()
                        and independent.casefold()!=name.casefold()):
                    ed['semantic_signature']['description'] = independent
                else:
                    ed['semantic_signature']['description'] = clock_doc.get('definition') or name
                candidates.append(ed)
        else:
            if len(candidates)==1:
                existing = native_rows.get((column,next(iter(items))))
                value=next(iter(items.values()))['value']
                subtype=re.search(r'\bapplicable (?:only )?to '+re.escape(str(value))+r'\b',
                                  clock_doc.get('definition',''),re.I)
                clock_label=_clock_label(clock_doc)
                equivalent=clock_label and clock_label.casefold()==candidates[0]['activity_label'].casefold()
                explicitly_types_activity = re.search(r'\b(?:code|type|kind|category)\b.{0,45}\b(?:work|activity|event|action|transaction)\b',
                                                      doc.get('definition',''),re.I)
                if not existing or not (equivalent or subtype or explicitly_types_activity):
                    continue
            proof = _read_memberships(connection,domain,group,candidates,contextual=contextual,
                                      require_complete=False)
            if proof:
                original,members=proof
                broad_index=next(i for i,ed in enumerate(group) if ed['id']==broad['id'])
                completeness=sum(map(len,members))==len(original[broad_index])
                result[column] = (candidates,original,members,completeness)
    return result


def _native_variant(template, definition, old_ids):
    """PURPOSE: Materialize the canonical owner in the binding representation used by the native linker.
    INPUT: Native template, runtime selector/label and exact legacy IDs. OUTPUT: Reviewed native binding with fresh links.
    """
    native = deepcopy(template)
    label = definition['activity_label']
    native.update(id=definition['id'], alpha=definition['alpha'], activity_label=label, activity_label_source=POLICY,
        activity_semantics={**definition['activity_semantics'],'status':'supported','occurrence_status':'supported',
                            'method':POLICY},
        activity_source=definition.get('activity_source'), encoding_interpretation=definition['encoding_interpretation'],
        interpretation_status='supported', validation_status='valid',
        documented_source_conditions=definition['documented_source_conditions'], semantic_signature=definition['semantic_signature'],
        physical_occurrence_discriminator=definition['physical_occurrence_discriminator'],
        canonical_source_ids=sorted(old_ids), alternative_labels=definition['alternative_labels'],
        conflict_relation_ids=[], concept_paths=[], event_entity_links=[], object_association_ids=[],
        entity_reviews={}, uncertainty=[], conflicts=[], source_row_key=definition['source_row_key'],
        extraction_status='executable')
    for key in ('pending_partition_broad_ids','partition_conflict','partition_reviews',
                'timestamp_pairing','occurrence_identity_rule_id','scoped_clock_evidence'):
        native.pop(key,None)
    return native


def _recording_review_refers_to_a_separate_clock(review, document, label, peer_refs):
    """PURPOSE: Resolve a rejected proxy reading when the owner is the explicitly documented recording action.
    INPUT: Preserved model review and own DD clock. OUTPUT: True only for the named, directly recorded action.
    """
    text = document.get('definition', '')
    if (review.get('status') != 'supported' or review.get('time_role') != 'recorded_time'
            or not re.match(r'(?i)^actual .+ recording time(?:[.;]|$)', text)
            or not (review.get('activity_name') or '').casefold().endswith(label.casefold())):
        return False
    own = document['id']
    own_cited = other_cited = False
    for item in review.get('citations', ()):
        ref, quote = item.get('evidence_id',''), item.get('quote','')
        if ref == own or ref.startswith(own+':'):
            own_cited |= bool(quote and quote in text)
        elif (ref in peer_refs or ref.rsplit(':', 1)[0] in peer_refs) and quote:
            other_cited = True
    return own_cited and other_cited


def _recover_documented_occurrence(native, unit, key, document, *, peer_refs=()):
    """PURPOSE: Admit a standalone independently stated actual action missing from the candidate inventory.
    INPUT: Unbound or unresolved generic clock record, its unique key and DD. OUTPUT: Native candidate or None.
    """
    label = _clock_label(document)
    existing = next((b for b in native if b['alpha']['kind']=='column' and not b.get('documented_source_conditions')),None)
    if not label or not key:
        return None
    current = deepcopy(existing or {})
    review = current.get('occurrence_review') or {}
    rejected = (review.get('occurrence')=='rejected' or
                (current.get('activity_semantics') or {}).get('occurrence_reason')=='column_interpretation_rejected_occurrence')
    if rejected:
        if not _recording_review_refers_to_a_separate_clock(review, document, label, peer_refs):
            return None
        current['superseded_occurrence_review'] = current.pop('occurrence_review')
        current['semantic_signature'] = {**current.get('semantic_signature', {}), 'action':label,
                                         'description':document['definition'], 'interpretation_status':'supported',
                                         'evidence_refs':[document['id']], 'method':'documented_column_clock'}
    identifier = existing['id'] if existing else f"E:{unit['table']}:column:{unit['ts_id']}@{unit['ts_id']}"
    alpha = {'kind':'column','column':None,'name':label,'value':None}
    activity = {'event_label':label,'code_meaning':label,'status':'supported','occurrence_status':'supported',
                'method':POLICY,'citations':[{'evidence_id':document['id'],'quote':document['definition']}]}
    return {**current,'id':identifier,'table':unit['table'],'ts_id':unit['ts_id'],
            'alpha':alpha,'activity_label':label,'activity_label_source':POLICY,'activity_semantics':activity,
            'activity_source':{'kind':'column','table':unit['table'],'timestamp_unit_id':unit['ts_id'],
                               'source_columns':list(unit['columns'])},
            'provenance':'rule','interpretation_status':'supported','validation_status':'valid',
            'encoding_interpretation':'column','evidence':[{'kind':'dd','ref':document['id'],'quote':document['definition']}],
            'occurrence_time_source':{'columns':list(unit['columns'])},'source_row_key':list(key),
            'extraction_status':'executable','documented_source_conditions':[]}


def construct_native(database, bindings, timestamps, table_keys, key_profiles, dictionary, matrix):
    """PURPOSE: Admit canonical native EDs before ET–ED linking and retain unresolved diagnostics.
    INPUT: Independently initialized extraction contracts; public clock, code, key and DD evidence.
    OUTPUT: Canonical native bindings, retired evidence, families, migration map and full-scan receipts.
    """
    from nl2eventlog.step1_understand.project_runtime_evidence_graph import project_event_definitions

    units={u['ts_id']:u for u in timestamps}
    by_id={b['id']:b for b in bindings}
    by_unit=defaultdict(list)
    for b in bindings:
        by_unit[b['ts_id']].append(b)
    profiles={'key_profiles':key_profiles,'timestamps':timestamps}
    scope_graph={'dbu_rewrite':profiles,'data_dictionary':dictionary,
                 'tables':[{'name':row['table'],'primary_key':row['pk']} for row in table_keys]}
    by_clock=defaultdict(list)
    for item in matrix:
        if (item.get('timed_rows',0)>0 and item.get('value_meaning') and
                item.get('value_semantics_status')=='supported' and
                item.get('clock_role') in {'business_occurrence','effective_time'}):
            by_clock[item['table'],item['ts_id']].append(item)
    project = project_event_definitions({'bindings':bindings,'timestamps':timestamps})
    domains,unsupported=occurrence_domains(project)
    domains=include_scalar_clock_domains(scope_graph,domains)
    docs={(r['table'],r['column']):r for r in dictionary.get('columns',())}
    unresolved=dict.fromkeys(unsupported,'unsupported_physical_occurrence_representation')
    migrations,families,proofs,retired={},[],[],[]
    with closing(connect_readonly(database)) as connection:
        connection.execute('BEGIN')
        for domain,group in sorted(domains.items(),key=lambda item:repr(item[0])):
            table, key, unit, clock, _ = domain
            valid,basis=documented_clock_scope(domain,scope_graph)
            before=summarize_sources(connection,domain,group,eligible=valid)
            row={'table':table,'source_key_columns':key,'timestamp_unit':unit,'timestamp_column':clock,
                 'validity':basis,'before':before['counts'],'before_pairs':before['pairs'],'after':before['counts'],
                 'structural':structural_pairs(group),'status':before['status']}
            proofs.append(row)
            if not group and valid and valid!='0' and before['counts'].get('missing'):
                peer_refs = {docs[table, other['columns'][0]]['id']
                             for other in timestamps if other['table']==table and other['ts_id']!=unit
                             and len(other['columns'])==1 and (table, other['columns'][0]) in docs}
                restored=_recover_documented_occurrence(by_unit[unit],units[unit],key,docs[table,clock],
                                                         peer_refs=peer_refs)
                if restored:
                    by_id[restored['id']]=restored
                    eds=project_event_definitions({'bindings':[restored],'timestamps':timestamps})
                    after=summarize_sources(connection,domain,eds,eligible=valid)
                    row.update(after=after['counts'],status=after['status'],decision='independent_documented_clock')
                else:
                    row['decision']='explicit_occurrence_label_unresolved'
                continue
            if not before['pairs']:
                continue
            broad=[ed for ed in group if ed['source_kind']=='column_event' and not ed.get('documented_source_conditions')]
            candidates = (_partitions(connection,domain,by_clock[table,unit],broad[0],group,scope_graph,docs)
                          if len(broad)==1 else {})
            complete={carrier:proposal for carrier,proposal in candidates.items() if proposal[3]}
            if complete:
                candidates=complete
            if len(candidates)!=1:
                reason='competing_semantic_partitions' if candidates else 'no_complete_evidenced_canonical_partition'
                # Preserve the unresolved evidence and disclose its actual source coverage.
                # Only the connected components involved in overlap are blocked.
                blocked={ed for pair in before['pairs'] for ed in pair['ed_ids']}
                unresolved.update(dict.fromkeys(blocked,reason))
                after=summarize_sources(connection,domain,[ed for ed in group if ed['id'] not in blocked],eligible=valid)
                row.update(after=after['counts'],status='Unresolved',decision=reason,blocked_ed_ids=sorted(blocked),
                           unresolved_occurrences=before['counts'].get('observed_overlap',0))
                continue
            carrier,(new,originals,parts,complete)=next(iter(candidates.items()))
            after=summarize_sources(connection,domain,new,eligible=valid)
            if after['pairs'] or (complete and after['counts'].get('missing')) or after['counts'].get('outside_validity'):
                raise ValueError(f'Canonical source ownership changed unexpectedly for {unit}')
            family_id='event_family:'+content_hash([unit,[ed['id'] for ed in new]])[:24]
            for ed,sources in zip(new,parts,strict=True):
                ancestors=[legacy['id'] for legacy,prior in zip(group,originals,strict=True) if sources & prior]
                siblings=[legacy for legacy,prior in zip(group,originals,strict=True) if prior==sources]
                ed['alternative_labels']=sorted({*ed['alternative_labels'],*(s['activity_label'] for s in siblings)})
                if original := next((e for e in siblings if e['activity_label']==ed['activity_label']),None):
                    ed['id']=original['id']
                by_id[ed['id']]=_native_variant(by_id[broad[0]['id']],ed,ancestors)
                by_id[ed['id']]['canonical_equivalent_source_ids']=sorted(row['id'] for row in siblings)
                by_id[ed['id']]['canonical_verified_occurrence_count']=len(sources)
            for ed,old_set in zip(group,originals,strict=True):
                replacements=[new_ed['id'] for new_ed,keys in zip(new,parts,strict=True) if old_set & keys]
                if ed['id'] not in replacements:
                    retired.append({**ed,'extraction_status':'retired','retirement_reason':POLICY})
                    by_id.pop(ed['id'],None)
                    migrations[ed['id']]={'status':'replaced_by_family' if complete else 'partially_represented',
                                          'replacement_ids':replacements}
                    if complete:
                        migrations[ed['id']]['family_id']=family_id
            if complete:
                families.append({'id':family_id,'label':broad[0]['activity_label'],
                                 'scope':'documented_canonical_occurrence_partition','source_table':table,
                                 'timestamp_column':clock,'broad_event_definition_id':broad[0]['id'],
                                 'member_event_definition_ids':[ed['id'] for ed in new],'phase':None,
                                 'evidence_ids':[docs[table,carrier]['id']],
                                 'proof':'native_complete_and_disjoint_source_memberships'})
            row.update(after=after['counts'],status=after['status'],carrier=carrier,
                       decision='canonical_partition' if complete else 'partial_canonical_partition_missing_meaning',
                       unresolved_occurrences=after['counts'].get('missing',0))
    rejected = [{**by_id.pop(identifier),'ownership_status':'unresolved','ownership_reason':reason}
                for identifier,reason in sorted(unresolved.items()) if identifier in by_id]
    for binding in by_id.values():
        binding['canonical_ownership_status'] = ('verified' if binding.get('extraction_status')=='executable'
                                                 else 'candidate_only')
    return list(by_id.values()), {'policy':POLICY,'domains':proofs,'retired_event_definitions':retired,
         'unresolved_candidates':rejected,'event_families':families,'event_definition_migration':migrations}
