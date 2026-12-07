"""Read-only semantic representations for the first two frozen Stage 2 roles."""

from collections import defaultdict
from functools import lru_cache
from threading import Lock
from types import FunctionType

from nl2eventlog.common.rank_evidence_documents import rank_documents
from nl2eventlog.common.runtime_input_contract import require_no_oracle_payload
from nl2eventlog.step2_retrieve_and_interpret.activity_case_evidence import event_card
from nl2eventlog.step2_retrieve_and_interpret.execute_model_roles import call_role
from nl2eventlog.step2_retrieve_and_interpret.minimal_evidence import make_evidence
from nl2eventlog.step2_retrieve_and_interpret.runtime import interpret as frozen
from nl2eventlog.step2_retrieve_and_interpret.selector_choices import select_case
from nl2eventlog.step2_retrieve_and_interpret.serialize_role_payloads import prepare_payload

SUMMARY_LIMIT = 1400
CASE_DETAIL_LIMIT = 600
INTENT_INSTRUCTIONS = (
    'Use the EEG Summary to clarify business vocabulary, instance granularity, and recorded '
    'lifecycle meaning. Preserve the original request, including explicitly stated groupings, '
    'events, roles, exclusions, and scope. Do not infer a restriction solely from the graph. '
    'Describe the intended business grain and any ambiguity in words. Do not select Entity Type '
    'or Event Definition identifiers. Decide whether the event scope is explicit from the original '
    'request. Do not turn an implicit request into an explicit event list.'
)
CASE_INSTRUCTIONS = (
    'The optional Event and relationship context is evidence about the business roles attached '
    'to a Case, not a requirement list or a selection rule. Preserve the analyst’s explicitly '
    'requested Case grain and population. For an implicit Case, infer the instance needed for '
    'the analytical purpose. An Entity without context remains selectable. Do not use the number '
    'or order of displayed events to choose a Case. A Case population applies to every event; '
    'a role may apply to only one event. Return the existing Case and scope handle, a displayed '
    'provisional handle if necessary, or the empty string.'
)


@lru_cache(maxsize=1)
def tokenizer():
    """PURPOSE: Use the common offline reference tokenizer. INPUT: None. OUTPUT: Fixed o200k encoding."""
    import tiktoken
    return tiktoken.get_encoding('o200k_base')


def size(data):
    """PURPOSE: Count compact JSON input without a model. INPUT: JSON-compatible evidence. OUTPUT: Serialized bytes and tokenizer units."""
    payload=prepare_payload(data,'compact')['serialized']
    return len(payload.encode()),len(tokenizer().encode_ordinary(payload))


def clone(function, **overrides):
    """PURPOSE: Substitute Pilot-local hooks in frozen flow. INPUT: Function and isolated globals. OUTPUT: Untouched shared original and a local callable."""
    copy=FunctionType(function.__code__,function.__globals__|overrides,
                      function.__name__,function.__defaults__,function.__closure__)
    copy.__kwdefaults__=function.__kwdefaults__
    return copy


def append_text(previous, text):
    """PURPOSE: Preserve frozen guidance when adding one role instruction. INPUT: Optional existing appendix and additive text. OUTPUT: Ordered system suffix."""
    return '\n'.join(filter(None,(previous,text)))


def case_catalog(graph, cases, scopes):
    """PURPOSE: Derive the same basic ET cards from a canonical or historical graph.
    INPUT: Graph and make_evidence Case/scopes. OUTPUT: Catalog consumable by the frozen role renderer.
    """
    entities={x['id']:x for x in graph['entity_types']}
    return [{'id':c['id'],'name':c['name'],'grain':entities[c['id']].get('instance_granularity') or c['meaning'],
        'definition':c['definition'],'populations':c['populations'],'scopes':c['scopes']} for c in cases],scopes


def clean(text, limit=140):
    """PURPOSE: Bound one business phrase. INPUT: Existing semantic wording. OUTPUT: Compact text, or empty string."""
    return ' '.join(str(text or '').split())[:limit]


class EEGViews:
    """Create semantic Summary and Case context from one immutable EEG."""

    def __init__(self,graph,encoder,summary_artifact=None):
        """PURPOSE: Precompute reusable semantic cards and the database Summary. INPUT: Read-only EEG and existing ranker's encoder. OUTPUT: Public representations with no model generation."""
        evidence, scopes=make_evidence(graph)
        self.catalog,self.scopes=case_catalog(graph,evidence['cases'],scopes)
        indexed={x['id']:x for x in graph['event_definitions']}
        self.event_rows={e['id']:event_card(indexed[e['id']]) for e in evidence['events']}
        self.event_source={e['id']:e['source_table'] for e in evidence['events']}
        self.business_meaning={c['id']:c.get('meaning') for c in evidence['cases']}
        self.names={c['id']:c['name'] for c in self.catalog}
        self.links=defaultdict(lambda:defaultdict(set))
        self.target_paths=defaultdict(set)
        for e in evidence['events']:
            full=indexed[e['id']]
            for path in e['paths']:
                et, pid=path['case_et_id'],path['id']
                self.target_paths[e['id']].add(et)
                reviewed=(full.get('entity_reviews') or {}).get(et,{}).get('attribution_paths',{}).get(pid,{})
                if reviewed.get('status')=='incompatible':
                    continue
                self.links[e['id']][et].update(clean(role,60) for role in (
                    path.get('role'), *path.get('role_evidence',{}), reviewed.get('role')
                ) if role)
        self.encoder=encoder
        self.rank_lock=Lock()
        self.ed_documents=[
            {'id':eid,'text':' '.join(dict.fromkeys(clean(x,256) for x in (
                row.get('label'),row.get('meaning'),row.get('carrier_meaning'),row.get('lifecycle')
            ) if x))}
            for eid,row in sorted(self.event_rows.items()) if row.get('label')]
        self.et_documents=[
            {'id':c['id'],'text':' '.join(dict.fromkeys(clean(x,256) for x in
                (c['name'],c['definition'],c['grain']) if x))}
            for c in self.catalog]
        self.summary,self.summary_stats=(self.build_summary() if summary_artifact is None else
                                         (summary_artifact["summary"],summary_artifact["stats"]))

    def build_summary(self):
        """PURPOSE: Build deduplicated business content once per graph with a token bound.
        INPUT: Semantic metadata and verified named links. OUTPUT: Reusable JSON and omission counts.
        """
        entities=[]
        semantic={c['id']:c for c in self.catalog}
        for case in sorted(self.catalog,key=lambda c:(c['name'],c['id'])):
            card={'entity':clean(case['name'],80),'instance':clean(case['grain'],100)}
            meaning=clean(self.business_meaning.get(case['id']),70)
            if meaning and meaning.casefold() not in {v.casefold() for v in card.values()}:
                card['meaning']=meaning
            definition=clean(case['definition'],90)
            if definition and definition.casefold() not in {v.casefold() for v in card.values()}:
                card['definition']=definition
            if card not in entities:
                entities.append(card)
        events={}
        relations={}
        for eid,data in sorted(self.event_rows.items()):
            label=clean(data.get('label'),100)
            if not label:
                continue
            phase=clean(data.get('lifecycle'),50)
            meaning=clean(data.get('meaning') or data.get('carrier_meaning'),110)
            key=(label.casefold(),phase.casefold())
            card=events.setdefault(key,{'event':label})
            if phase:
                card['lifecycle']=phase
            if meaning and meaning.casefold()!=label.casefold():
                card.setdefault('meaning',meaning)
            for et, roles in self.links[eid].items():
                for role in sorted(roles):
                    relations.setdefault((self.names[et],role),set()).add(label)
            # Source entities and grounds without a named relationship still carry business context.
            if not any(self.links[eid].values()):
                own=sorted(et for et in self.target_paths[eid] if et in semantic
                           and any(p['table']==self.event_source[eid]
                                   for p in semantic[et]['populations']))
                if own:
                    card.setdefault('recorded_for',self.names[own[0]])
        records=sorted(events.values(),key=lambda row:(row['event'].casefold(),row.get('lifecycle','')))
        relation_rows=[{'entity':entity,'role':role,'events':sorted(labels)[:3]}
                       for (entity,role),labels in sorted(relations.items())]
        summary={'entities':entities,'events':records,'relationships':[]}
        if size(summary)[1]>SUMMARY_LIMIT-170:
            for row in entities:
                row.pop('definition',None)
        if size(summary)[1]>SUMMARY_LIMIT-170:
            for row in records:
                row.pop('meaning',None)
        for row in relation_rows:
            summary['relationships'].append(row)
            if size(summary)[1]>SUMMARY_LIMIT:
                summary['relationships'].pop()
        while size(summary)[1]>SUMMARY_LIMIT and summary['events']:
            summary['events'].pop()
        while size(summary)[1]>SUMMARY_LIMIT and summary['entities']:
            summary['entities'].pop()
        stats={'entities_total':len({(c['name'],c['grain']) for c in self.catalog}),
               'events_total':len(events),'relationships_total':len(relations)}
        stats.update({f'{key}_sent':len(value) for key,value in summary.items()})
        require_no_oracle_payload(summary)
        return summary,stats

    @lru_cache(maxsize=48)
    def related_cases(self,request):
        """PURPOSE: Rank EDs and ETs with existing BM25, embedding and RRF.
        INPUT: Original request, independent of Intent treatment. OUTPUT: Ordered semantic additions per ET.
        """
        with self.rank_lock:
            eds=rank_documents(request,self.ed_documents,encoder=self.encoder)
            ets=rank_documents(request,self.et_documents,encoder=self.encoder)
        ed_rank={row['id']:i for i,row in enumerate(eds,1) if row['similarity']['rrf']>0}
        et_rank={row['id']:i for i,row in enumerate(ets,1) if row['similarity']['rrf']>0}
        matches=defaultdict(dict)
        for eid in ed_rank:
            event=self.event_rows[eid]
            label=clean(event['label'],100)
            for et in sorted(self.target_paths[eid]):
                if et in self.names:
                    group=matches[et].setdefault(label.casefold(),{'event':label,'roles':set(),'rank':ed_rank[eid]})
                    group['roles'].update(self.links[eid].get(et,()))
        ordering=[]
        for et, rows in matches.items():
            evidence_rank=min(r['rank'] for r in rows.values())
            rank_score=1/(60+evidence_rank)+(1/(60+et_rank[et]) if et in et_rank else 0)
            compact=[{'event':r['event'],**({'roles':sorted(r['roles'])} if r['roles'] else {})}
                     for r in sorted(rows.values(),key=lambda r:(r['rank'],r['event']))[:3]]
            ordering.append((rank_score,et,compact))
        return sorted(ordering,key=lambda x:(-x[0],x[1]))

    def case_payload(self, payload, catalog):
        """PURPOSE: Attach only business Event and Role context while retaining every Case and Scope.
        INPUT: Frozen base payload and matching catalog. OUTPUT: Input with a bounded semantic enrichment.
        """
        cases=[dict(case) for case in payload['cases']]
        wire={**payload,'cases':cases}
        locations={et['id']:i for i,et in enumerate(catalog)}
        base=size(wire)[1]
        for _,et,events in self.related_cases(payload['original_request'])[:5]:
            if et not in locations:
                continue
            card=cases[locations[et]]
            card['related_events']=events
            if size(wire)[1]-base>CASE_DETAIL_LIMIT:
                del card['related_events']
        require_no_oracle_payload(wire)
        return wire

    def interpret(self,database,question,*,index,client,model,summary,case_context,top2=False,partial_execution=False):
        """PURPOSE: Apply the two representation switches while keeping all frozen selection and validation.
        INPUT: Public data, provider and factorial switches. OUTPUT: Frozen Stage 2 result and exact wire receipts.
        """
        replacements={}
        if summary:
            def intent_call(role,payload,llm,backbone,*args,**kwargs):
                """PURPOSE: Add the cached Summary to Call 1. INPUT: Original Intent call. OUTPUT: Original response schema."""
                kwargs['system_appendix']=append_text(kwargs.get('system_appendix'),INTENT_INSTRUCTIONS)
                return call_role(role,payload|{'eeg_summary':self.summary},llm,backbone,*args,**kwargs)
            replacements['call_role']=intent_call
        if case_context:
            def short_case(question,intent,catalog,scopes,client,model,audits,*,provisional=(),evidence=None,
                           encoder=None,trace=None,rank_cases=False):
                """PURPOSE: Replace the full implicit view with the small two-factor Case view.
                INPUT: Frozen Case selector arguments. OUTPUT: Same Case and Scope selection contract.
                """
                def case_call(role,payload,llm,backbone,*args,**kwargs):
                    """PURPOSE: Attach Event/Role hints while preserving offered handles."""
                    wire=self.case_payload(payload,catalog)
                    kwargs['system_appendix']=append_text(kwargs.get('system_appendix'),CASE_INSTRUCTIONS)
                    if trace is not None:
                        trace['added_event_role_profiles']=sum('related_events' in row for row in wire['cases'])
                        trace['extra_case_tokens_estimated']=size(wire)[1]-size(payload)[1]
                    return call_role(role,wire,llm,backbone,*args,**kwargs)
                selector=clone(select_case,call_role=case_call)
                return selector(question,intent,catalog,scopes,client,model,audits,provisional=provisional,
                                rank_cases=rank_cases)
            def no_legacy_case_view(_lookup,_case_ids):
                """PURPOSE: Skip unused full implicit view when B is enabled. INPUT: Frozen lookup. OUTPUT: Empty pre-render value."""
                return {'event_catalog':[]}
            replacements.update(select_case=short_case,compact_evidence=no_legacy_case_view)
        run=clone(frozen,**replacements) if replacements else frozen
        return run(database,question,index=index,client=client,model=model,encoder=self.encoder,top2=top2,
                   partial_execution=partial_execution)
