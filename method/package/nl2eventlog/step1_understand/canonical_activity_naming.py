"""Review canonical display semantics in batches while keeping extraction evidence immutable."""

from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import json
import time

from jsonschema import Draft202012Validator

from nl2eventlog.common.graph_identifiers import content_hash
from nl2eventlog.common.llm_usage import chat_settings
from nl2eventlog.common.prompt_loader import load_prompt
from nl2eventlog.common.runtime_input_contract import RuntimeInputError, require_no_oracle_payload
from nl2eventlog.step1_understand.canonical_naming_evidence import (
    GENERIC, batch_payload, group_targets, historical_card, name_key, naming_inputs,
)
from nl2eventlog.step1_understand.canonical_naming_fallback import (
    DETERMINISTIC_FALLBACK, EXISTING_NAME_PRESERVED, LLM_VALIDATED, RESOLVED, SEMANTIC_UNRESOLVED,
    activity_stage as _stage, fallback_name,
)
from nl2eventlog.step1_understand.resolve_activity_meanings import activity_label_issue


POLICY = 'canonical-activity-naming-v1'
ROLE = 'canonical_activity_naming'
PROMPT = load_prompt('step1_understand', 'name_canonical_activities')
DISPOSITIONS = ['synonym','broader','narrower','attribute','other_stage','incorrect','unresolved']


def _record(**fields):
    """PURPOSE: Create a strict response object schema. INPUT: Declared properties. OUTPUT: Required fields only."""
    return {'type':'object','properties':fields,'required':list(fields),'additionalProperties':False}


TEXT = {'type':'string'}
TEXTS = {'type':'array','items':TEXT}
JUDGMENT = _record(candidate_ref=TEXT, disposition={'type':'string','enum':DISPOSITIONS}, reason=TEXT,
                   evidence_ids=TEXTS)
CONCEPT = _record(name=TEXT, relationship={'type':'string','enum':['broader','narrower','related']},
                  evidence_ids=TEXTS)
RESULT = _record(ed_id=TEXT, canonical_name=TEXT, business_definition=TEXT,
                 status={'type':'string','enum':['resolved','unresolved','physical_review_required']},
                 reason=TEXT,evidence_ids=TEXTS, semantic_features=TEXTS,
                 related_concepts={'type':'array','items':CONCEPT},
                 candidate_judgments={'type':'array','items':JUDGMENT})
SCHEMA = _record(results={'type':'array','items':RESULT})
VALIDATOR = Draft202012Validator(RESULT)


def _json(value):
    """PURPOSE: Serialize exact provider payloads reproducibly. INPUT: JSON-safe evidence. OUTPUT: Canonical text."""
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'))


def _bounds(payload):
    """PURPOSE: Reserve provider input and output capacity conservatively.
    INPUT: Complete batch including context and schema. OUTPUT: UTF-8 input bound and output token allowance.
    """
    input_bound = len(_json(payload).encode()) + len(PROMPT.encode()) + len(_json(SCHEMA).encode()) + 256
    output = 256 + sum(320 + 105*len(card['original_candidates']) for card in payload['events'])
    return input_bound, output


def plan_batches(bindings, originals, timestamps, dictionary, schema, references, config):
    """PURPOSE: Pack nearby clocks while respecting provider and configurable budgets.
    INPUT: Same verified evidence used by the runtime, model and concurrency configuration.
    OUTPUT: Packets, over-budget IDs and number of existing names reused.
    """
    cards, neighbors, evidence = naming_inputs(bindings, originals, timestamps, dictionary, schema, references)
    batches, skipped, current = [], [], []
    active = sum(ed.get('extraction_status')=='executable' for ed in bindings)

    def fits(packet):
        """PURPOSE: Check budget without dropping any candidate evidence. INPUT: Proposed packet. OUTPUT: Fit."""
        n, out = _bounds(packet)
        return (len(packet['events'])<=config.semantic_signature_batch_size and
                n<=config.canonical_naming_input_budget and out<=config.canonical_naming_output_budget and
                n+out<=config.canonical_naming_context_window)

    for _, family in group_targets(cards):
        proposed = batch_payload([*current,*family],neighbors,evidence)
        if fits(proposed):
            current.extend(family)
            continue
        if current:
            batches.append(batch_payload(current,neighbors,evidence))
            current=[]
        if fits(batch_payload(family,neighbors,evidence)):
            current=family
        else:
            # Every oversized owner is recorded. Full original evidence is never truncated.
            for card in family:
                if not fits(batch_payload([card],neighbors,evidence)):
                    skipped.append(card['ed_id'])
                elif fits(batch_payload([*current,card],neighbors,evidence)):
                    current.append(card)
                else:
                    batches.append(batch_payload(current,neighbors,evidence))
                    current=[card]
    if current:
        batches.append(batch_payload(current,neighbors,evidence))
    return batches, skipped, active-len(cards)


def _check(entry, card):
    """PURPOSE: Admit a response only for its own ED with scoped evidence and complete historical judgments.
    INPUT: One model response and the exact card sent. OUTPUT: Stable error code or None. Semantic truth is not inferred.
    """
    if not VALIDATOR.is_valid(entry):
        return 'invalid_response_schema'
    supplied = set(card['evidence_ids'])
    history = card['original_candidates']
    decisions = entry['candidate_judgments']
    refs = [item['candidate_ref'] for item in decisions]
    if entry['ed_id']!=card['ed_id'] or len(refs)!=len(set(refs)) or set(refs)!=set(history):
        return 'missing_duplicate_or_foreign_candidate_judgment'
    if (not entry['reason'].strip() or
            any(not seq or not set(seq)<=supplied for seq in
                [entry['evidence_ids'],*(j['evidence_ids'] for j in decisions)]) or
            any(not j['reason'].strip() for j in decisions)):
        return 'invalid_evidence_or_reason'
    for related in entry['related_concepts']:
        refs_for_relation = set(related['evidence_ids'])
        if not refs_for_relation:
            return 'invalid_evidence_or_reason'
        foreign = refs_for_relation - supplied
        if foreign and (related['relationship']!='related' or not refs_for_relation & supplied or
                        not any(foreign <= set(peer['evidence_ids'])
                                for peer in card.get('comparison_evidence', {}).values())):
            return 'invalid_evidence_or_reason'
    if entry['status']!='resolved':
        return None
    name, definition = entry['canonical_name'].strip(), entry['business_definition'].strip()
    phase, accepted_phase = _stage(card['current_name']), _stage(name)
    if (activity_label_issue(name) or name_key(name) in GENERIC or len(definition.split())<5
            or name_key(definition)==name_key(name) or (phase and accepted_phase and phase!=accepted_phase)):
        return 'unusable_name_definition_or_lifecycle'
    for decision in decisions:
        if decision['disposition']=='synonym':
            alias = history[decision['candidate_ref']]
            alias_name = alias.get('name')
            alias_phase = _stage(alias_name)
            if (activity_label_issue(alias_name) or name_key(alias_name) in GENERIC or
                    (alias.get('candidate_id') not in card['equivalent_source_ids'] and
                     name_key(alias_name)!=name_key(card['current_name'])) or
                    (alias_phase and (phase or accepted_phase) and alias_phase!=(phase or accepted_phase))):
                return 'unsupported_synonym_scope_or_lifecycle'
    return None


def _resolve_packet(packet, llm, config, cached):
    """PURPOSE: Process one independent batch with a single targeted correction.
    INPUT: Immutable packet, optional SDK client, configured backbone and validated cache peers. OUTPUT: Decisions and audit.
    """
    started = time.perf_counter()
    model = config.model
    by_id = {card['ed_id']:card for card in packet['events']}
    completed, issues, attempts = dict(cached), {}, []
    remaining = [eid for eid in by_id if eid not in completed]
    if not remaining:
        return completed, {}, {'attempts':[],'seconds':0}
    if llm is None:
        return completed, dict.fromkeys(remaining,'no_naming_client'), {'attempts':[],'seconds':0}
    for attempt in range(2):
        subset = bool(attempt or cached)
        work = packet if not subset else {
            **packet, 'events':[by_id[eid] for eid in remaining],
            'correction':{eid:issues[eid] for eid in remaining if eid in issues},
            'already_reviewed_neighbors':[{'ed_id':eid,'name':row['canonical_name']}
                                          for eid,row in sorted(completed.items()) if row['status']=='resolved'],
        }
        # Keep only the shared evidence needed by the retried owners. Neighboring hints remain available.
        if subset:
            allowed = {key for card in work['events'] for key in card['evidence_ids']}
            allowed.update(key for card in work['events'] for peer in card.get('comparison_evidence', {}).values()
                           for key in peer['evidence_ids'])
            work['shared_evidence'] = {key:record for key,record in packet['shared_evidence'].items() if key in allowed}
        try:
            require_no_oracle_payload(work)
        except RuntimeInputError:
            issues.update(dict.fromkeys(remaining,'forbidden_evidence_field'))
            break
        input_bound, output = _bounds(work)
        if (input_bound > config.canonical_naming_input_budget or
                input_bound + output > config.canonical_naming_context_window):
            issues.update(dict.fromkeys(remaining,'retry_token_budget_exceeded'))
            break
        trace = {'target_ids':remaining.copy(),'status':'started'}
        attempts.append(trace)
        try:
            reply = llm.chat.completions.create(model=model, **chat_settings(model),
                max_completion_tokens=output,
                response_format={'type':'json_schema','json_schema':{'name':ROLE,'strict':True,'schema':SCHEMA}},
                messages=[{'role':'system','content':PROMPT},{'role':'user','content':_json(work)}])
            usage = getattr(reply,'usage',None)
            trace.update(input_tokens=getattr(usage,'prompt_tokens',0) or 0,
                         output_tokens=getattr(usage,'completion_tokens',0) or 0,
                         status='received')
        except Exception as exc:
            trace.update(status='provider_error',error_type=type(exc).__name__)
            issues.update(dict.fromkeys(remaining,'provider_error'))
            break
        try:
            parsed = json.loads(reply.choices[0].message.content)
            rows = parsed['results']
            if not isinstance(rows,list) or set(parsed)!={'results'}:
                raise ValueError('bad_envelope')
        except (ValueError, KeyError, TypeError, AttributeError, IndexError):
            trace['status']='invalid_envelope'
            issues.update(dict.fromkeys(remaining,'invalid_response_envelope'))
            continue
        valid_rows = [row for row in rows if isinstance(row,dict) and isinstance(row.get('ed_id'),str)]
        counts = Counter(row['ed_id'] for row in valid_rows)
        outputs = {row['ed_id']:row for row in valid_rows}
        trace['unexpected_count'] = sum(n for eid,n in counts.items() if eid not in remaining)
        for eid in remaining:
            issue = ('missing_or_duplicate_response' if counts[eid]!=1 else _check(outputs[eid],by_id[eid]))
            if issue:
                issues[eid]=issue
            else:
                completed[eid]=outputs[eid]
                issues.pop(eid,None)
        remaining=[eid for eid in remaining if eid in issues]
        if not remaining:
            break
    return completed, issues, {'attempts':attempts,'seconds':time.perf_counter()-started}


def _review_batches(bindings, originals, timestamps, dictionary, schema, references, config, *, llm, cache):
    """PURPOSE: Submit bounded naming batches and reuse the existing Step 1 response cache.
    INPUT: Verified native bindings and only public evidence. OUTPUT: Serializable presentation receipt and audits.
    """
    packets, oversized, reused = plan_batches(bindings,originals,timestamps,dictionary,schema,references,config)
    audits, pending = [], {}
    receipt={'policy':POLICY,'reviews':{},'reusing_existing':reused,
             'unresolved':dict.fromkeys(oversized,'naming_batch_token_budget_exceeded')}
    for packet in packets:
        key = ROLE+':'+content_hash([POLICY,PROMPT,SCHEMA,config.digest(),chat_settings(config.model),packet])
        cards = {item['ed_id']:item for item in packet['events']}
        try:
            candidate = cache.get(key) if cache is not None else None
        except Exception as exc:
            candidate = None
            audits.append({'kind':ROLE,'task':ROLE,'actual_model_call':False,'failure':'naming_cache_read_error',
                           'error_type':type(exc).__name__})
        cached = {}
        if isinstance(candidate,dict):
            cached = {eid:entry for eid,entry in candidate.items()
                      if eid in cards and not _check(entry,cards[eid])}
        pending[key]=(packet,cards,cached)
    with ThreadPoolExecutor(max_workers=config.canonical_naming_workers) as executor:
        jobs = {key:executor.submit(_resolve_packet,packet,llm,config,cached)
                for key,(packet,_,cached) in pending.items()}
        for key,job in jobs.items():
            packet,cards,cached = pending[key]
            try:
                decisions,issues,trace = job.result()
            except Exception as exc:
                decisions = dict(cached)
                issues = dict.fromkeys(cards.keys()-cached.keys(),'naming_batch_error')
                trace = {'attempts':[],'seconds':0,'failure':'naming_batch_error','error_type':type(exc).__name__}
            if cache is not None and decisions:
                try:
                    cache[key]=decisions
                except Exception as exc:
                    audits.append({'kind':ROLE,'task':ROLE,'actual_model_call':False,'failure':'naming_cache_write_error',
                                   'error_type':type(exc).__name__})
            receipt['unresolved'].update(issues)
            receipt['reviews'].update({eid:{'decision':decisions.get(eid),
                                           'original_candidates':card['original_candidates'],
                                           'evidence':{k:packet['shared_evidence'][k] for k in card['evidence_ids']},
                                           'comparison_evidence':{
                                               peer_id:{'name':peer['name'], 'evidence':{
                                                   k:packet['shared_evidence'][k] for k in peer['evidence_ids']}}
                                               for peer_id,peer in card.get('comparison_evidence', {}).items()}}
                                       for eid,card in cards.items()})
            usage = {k:sum(a.get(k,0) for a in trace['attempts']) for k in ('input_tokens','output_tokens')}
            audits.append({'kind':ROLE,'task':ROLE,'cache_hit':len(cached)==len(cards),
                           'cached_events':len(cached),'event_count':len(cards),
                           'actual_model_call':bool(trace['attempts']),'usage':usage,**trace})
    return receipt, audits


def review_canonical_names(bindings, originals, timestamps, dictionary, schema, references, config, *, llm=None,
                           cache=None):
    """PURPOSE: Return a display decision for every executable Canonical ED.
    INPUT: Native owners and public semantics. OUTPUT: Complete presentation receipt and best-effort batch audits.
    """
    owners = [ed for ed in bindings if ed.get('extraction_status')=='executable']
    try:
        receipt, audits = _review_batches(bindings, originals, timestamps, dictionary, schema, references, config,
                                          llm=llm, cache=cache)
    except Exception as exc:
        receipt = {'policy':POLICY,'reviews':{},'reusing_existing':0,
                   'unresolved':dict.fromkeys((ed['id'] for ed in owners),'naming_stage_error')}
        audits = [{'kind':ROLE,'task':ROLE,'actual_model_call':False,'failure':'naming_stage_error',
                   'error_type':type(exc).__name__}]
    history = {}
    for original in originals:
        try:
            history[original['id']] = historical_card(original)
        except Exception as exc:
            audits.append({'kind':ROLE,'task':ROLE,'actual_model_call':False,'failure':'naming_history_error',
                           'error_type':type(exc).__name__})
    clocks = {(unit.get('ts_id') or unit.get('id')):unit for unit in timestamps}
    outputs = {}
    for ed in owners:
        eid = ed['id']
        review = receipt['reviews'].get(eid) or {}
        decision = review.get('decision')
        ancestors = {source:history[source] for source in (ed.get('canonical_source_ids') or ()) if source in history}
        evidence = review.get('original_candidates') or ancestors
        clock = {**clocks.get(ed.get('ts_id'), {}), **(ed.get('occurrence_time_source') or {})}
        fallback = fallback_name({**ed, 'occurrence_time_source':clock}, evidence,
                                 decision if decision and decision['status']!='resolved' else None)
        outputs[eid] = _approved_output(decision, fallback)
    receipt['outputs'] = outputs
    return receipt, audits


def _approved_output(decision, fallback):
    """PURPOSE: Select a validated LLM decision or the available deterministic presentation.
    INPUT: Scoped decision and fail-safe output. OUTPUT: Complete presentation with recovery retained.
    """
    if decision and decision.get('status')=='resolved':
        return {'name':decision['canonical_name'].strip(),'business_definition':decision['business_definition'].strip(),
                'method':LLM_VALIDATED,'semantic_status':RESOLVED,'historical_evidence':fallback['historical_evidence'],
                'fallback':fallback}
    return fallback


def _publish_review(ed, review):
    """PURPOSE: Prepare validated display fields atomically. INPUT: One ED and its approved receipt.
    OUTPUT: Presentation patch only. Physical and relational fields are never written here.
    """
    decision = review['decision']
    history = review['original_candidates']
    name = decision['canonical_name'].strip()
    definition = decision['business_definition'].strip()
    if activity_label_issue(name) or not definition:
        raise ValueError('Invalid saved canonical presentation')
    rejected = {name_key(history[j['candidate_ref']].get('name')) for j in decision['candidate_judgments']
                if j['disposition'] in {'incorrect','other_stage','unresolved'}}
    aliases = sorted({history[j['candidate_ref']]['name'] for j in decision['candidate_judgments']
                      if j['disposition']=='synonym' and name_key(history[j['candidate_ref']]['name'])!=name_key(name)
                      and name_key(history[j['candidate_ref']]['name']) not in rejected})
    meanings = dict(ed.get('activity_semantics') or {})
    if name_key(meanings.get('code_meaning')) in rejected:
        meanings['code_meaning']=None
    citations = []
    for key in decision['evidence_ids']:
        entry = review['evidence'][key]
        if quote := entry.get('quote') or entry.get('definition') or entry.get('description') or entry.get('row_grain'):
            citations.append({'evidence_id':key,'quote':quote})
    if citations:
        meanings['citations']=list({(c.get('evidence_id'),c.get('quote')):c
                                    for c in [*citations,*(meanings.get('citations') or [])]
                                    if isinstance(c,dict)}.values())
    meanings['event_label']=definition
    signature = dict(ed.get('semantic_signature') or {})
    signature.update(action=name,description=definition,naming_status='resolved',
                     distinguishing_features=decision['semantic_features'],
                     related_business_concepts=decision['related_concepts'],
                     naming_evidence_ids=decision['evidence_ids'])
    return {'activity_label_source':POLICY,'alternative_labels':aliases,
            'activity_semantics':meanings,'semantic_signature':signature}


def apply_canonical_names(graph, receipt):
    """PURPOSE: Publish a nonempty display label without touching physical or relational decisions.
    INPUT: Finalized runtime graph and current or legacy presentation receipt. OUTPUT: In-place display fields and audit.
    """
    unresolved = dict(receipt.get('unresolved') or {})
    reviews = receipt.get('reviews') or {}
    outputs = receipt.get('outputs') or {}
    methods, semantic_statuses = Counter(), Counter()
    for ed in graph['event_definitions']:
        if ed.get('extraction_status')!='executable':
            continue
        eid = ed['id']
        review = reviews.get(eid) or {}
        decision = review.get('decision') or {}
        if decision and decision.get('status')!='resolved':
            unresolved[eid] = decision.get('reason') or 'semantic_review_unresolved'
        legacy_signature = ed.get('semantic_signature') or {}
        presentation = outputs.get(eid)
        patch = {}
        try:
            if presentation is None:
                fallback = fallback_name(ed, review.get('original_candidates') or {},
                                         decision if decision.get('status')!='resolved' else None)
                presentation = _approved_output(decision, fallback)
            if not isinstance(presentation.get('name'), str) or not presentation['name'].strip():
                raise ValueError('Missing canonical presentation name')
            if presentation['method']==LLM_VALIDATED:
                patch = _publish_review(ed, review)
        except Exception as exc:
            unresolved[eid] = 'naming_publication_error:'+type(exc).__name__
            presentation = (presentation or {}).get('fallback') or fallback_name(ed, {})
        if presentation['method']!=LLM_VALIDATED:
            if ed.get('alternative_labels') and legacy_signature.get('naming_status')!='resolved':
                patch['alternative_labels'] = []
            if presentation['method']==DETERMINISTIC_FALLBACK:
                patch['activity_label_source'] = DETERMINISTIC_FALLBACK

        signature = dict(patch.get('semantic_signature', legacy_signature))
        if presentation['method']==DETERMINISTIC_FALLBACK:
            signature['action'] = presentation['name']
            signature['description'] = presentation['business_definition']
        if 'fallback_error' in presentation and presentation['method']!=LLM_VALIDATED:
            unresolved.setdefault(eid, 'naming_fallback_error:'+presentation['fallback_error'])
        if presentation['semantic_status']==SEMANTIC_UNRESOLVED and legacy_signature.get('naming_status')!='resolved':
            signature['naming_status'] = 'unresolved'
        signature.update(naming_method=presentation['method'], naming_semantic_status=presentation['semantic_status'],
                         naming_business_definition=presentation['business_definition'])
        if presentation['historical_evidence']:
            signature['naming_historical_evidence'] = presentation['historical_evidence']
        name = presentation['name']
        ed.update(patch, activity_label=name,activity=name,alpha={**(ed.get('alpha') or {}),'name':name},
                  semantic_signature=signature)
        methods[presentation['method']]+=1
        semantic_statuses[presentation['semantic_status']]+=1
    graph['canonical_naming_summary'] = {'policy':receipt.get('policy',POLICY),
        'reusing_existing':receipt.get('reusing_existing',0),'unresolved':unresolved,
        'method_counts':dict(methods),'semantic_status_counts':dict(semantic_statuses),
        'named_executable_count':sum(methods.values())}
