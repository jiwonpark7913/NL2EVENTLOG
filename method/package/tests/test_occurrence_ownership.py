"""Source ownership and row-complete canonical construction without model or evaluator."""

from collections import Counter
import sqlite3

from nl2eventlog.step1_understand.canonical_event_ownership import _plan, _rebind
from nl2eventlog.step1_understand.occurrence_uniqueness import (
    documented_clock_scope, occurrence_domains, structural_pairs, summarize_sources,
)
from nl2eventlog.step1_understand.validate_event_attribution_paths import _json_key


CLOCKS = ('started_at', 'reported_at')


def source_database():
    """PURPOSE: Build independent relational coverage fixture. INPUT: None. OUTPUT: In-memory SQLite."""
    db = sqlite3.connect(':memory:')
    db.executescript("""
        CREATE TABLE operations (id TEXT PRIMARY KEY, operation TEXT, started_at TEXT,
                                 reported_at TEXT, planned_at TEXT, line TEXT);
        INSERT INTO operations VALUES
            ('001', 'A', '08:00', '09:00', '07:00', 'L1'),
            ('002', 'I', '09:00', '10:00', '08:00', 'L2'),
            ('003', 'I', '11:00', '12:00', '10:00', 'L3'),
            ('004', 'A', NULL, NULL, '10:00', 'L1');
        CREATE TABLE operation_cases (id TEXT, case_key TEXT, role TEXT);
        INSERT INTO operation_cases VALUES
            ('001','case-1','performed'), ('002','case-2','performed'),
            ('002','case-3','performed'), ('003','case-3','performed');
    """)
    return db


def legacy_definition(name, clock, value=None, label=None):
    """PURPOSE: Make a standard projected definition. INPUT: Legacy name, clock and optional carrier. OUTPUT: ED."""
    broad = value is None
    return {'id':name,'source_kind':'column_event' if broad else 'row_activity',
            'ts_id':'TS:operations.'+clock,'timestamp_columns':[clock],
            'timestamp_candidates':[{'kind':'direct','column':clock}], 'source_table':'operations',
            'source_row_key':['id'],'physical_occurrence_discriminator':'clock:'+clock,
            'activity_column':None if broad else 'operation','activity_semantics':{},
            'raw_values':[] if broad else [value],
            'activity_label':label or name,'extraction_status':'executable',
            'documented_source_conditions':[],
            'row_selection':{'kind':'equals','column':'operation','value':value} if not broad else {'kind':'all'}}


def public_context():
    """PURPOSE: Model independent public clock and code evidence. INPUT: None. OUTPUT: DD and resolved carriers."""
    prose = {'started_at':'Actual operation start','reported_at':'Actual operation reporting',
             'planned_at':'Scheduled operation completion'}
    graph = {'data_dictionary':{'columns':[]},'timestamp_units':[],'carrier_timestamp_matrix':[]}
    for col, definition in prose.items():
        unit = 'TS:operations.'+col
        graph['data_dictionary']['columns'].append(
            {'id':col,'table':'operations','column':col,'definition':definition})
        role = 'business_occurrence' if col in CLOCKS else 'scheduled_time'
        graph['timestamp_units'].append({'ts_id':unit,'semantic_role':role,'role_status':'supported',
                                         'confidence_basis':'explicit_dictionary'})
        for code,name in [('A','Assembly operation'),('I','Inspection operation')]:
            graph['carrier_timestamp_matrix'].append({'table':'operations','ts_id':unit,'carrier':'operation',
                'value':code,'timed_rows':2,'value_semantics_status':'supported','value_citations':['public dictionary'],
                'value_meaning':name,'clock_role':role})
    return graph


def test_independent_clock_fixture_yields_four_owner_sets_for_six_occurrences():
    """PURPOSE: Verify multiple EDs per clock with no row-specific or line split. INPUT: Synthetic DB. OUTPUT: Assertions."""
    db = source_database()
    graph = public_context()
    labels = {}
    for clock in CLOCKS:
        old = [legacy_definition('broad',clock),legacy_definition('A',clock,'A'),legacy_definition('I',clock,'I')]
        domain, group = next(iter(occurrence_domains(old)[0].items()))
        eligible,_ = documented_clock_scope(domain,graph)
        before = summarize_sources(db,domain,group,eligible=eligible)
        assert before['counts']['conflict']==3
        candidates, originals, partitions = _plan(db,domain,group,graph,{})
        after = summarize_sources(db,domain,candidates,eligible=eligible)
        labels.update({ed['activity_label']:len(keys) for ed,keys in zip(candidates,partitions,strict=True)})
        assert after['counts']=={'scanned_rows':4,'valid':3,'unique':3,'untimed':1}
        assert len(originals[0])==len(set.union(*partitions))
        assert all(ed['activity_column']=='operation' for ed in candidates)
    assert labels=={'Assembly operation started':1,'Inspection operation started':2,
                    'Assembly operation reported':1,'Inspection operation reported':2}


def test_missing_and_repeated_labels_have_different_ownership_states():
    """PURPOSE: Keep confirmed duplicate labels and missing occurrences separate. INPUT: Fixture. OUTPUT: Assertions."""
    db=source_database()
    eds=[legacy_definition('overlap-1','reported_at','A','Same activity'),
         legacy_definition('overlap-2','reported_at','A','Same activity')]
    domain,group=next(iter(occurrence_domains(eds)[0].items()))
    eligible,_=documented_clock_scope(domain,public_context())
    full=summarize_sources(db,domain,group,eligible=eligible)
    assert full['counts']['valid']==3
    assert full['counts']['missing']==2
    assert full['counts']['same_label_overlap']==1
    assert len(full['pairs'])==1
    assert summarize_sources(db,domain,group,eligible=eligible,within="s0.id='002'")['status']==         'Sampled — No Conflict Observed'
    assert summarize_sources(db,domain,[],eligible=eligible)['counts']['missing']==3
    planned=next(iter(occurrence_domains([legacy_definition('plan','planned_at')])[0]))
    assert documented_clock_scope(planned,public_context())[0]=='0'
    assert structural_pairs([*eds[:1],legacy_definition('I','reported_at','I')])[0]['status']=='Unresolved'
    assert structural_pairs([*eds[:1],legacy_definition('I','reported_at','I')],('operation',))[0]['status']==         'Structurally Proven'


def test_verified_owner_migration_conserves_case_multiplicity_and_business_role():
    """PURPOSE: Prove the role path is conserved with multi-Case membership. INPUT: Fixture. OUTPUT: Assertions."""
    db=source_database()
    graph=public_context()
    old=[legacy_definition('broad','reported_at'),legacy_definition('A','reported_at','A')]
    domain,group=next(iter(occurrence_domains(old)[0].items()))
    target,legacy,members=_plan(db,domain,group,graph,{})
    source_id=_json_key('src',('id',))
    sql=(f'SELECT {source_id} AS source_event_id, c.case_key AS case_id FROM operations src '
         'JOIN operation_cases c ON src.id=c.id WHERE src.reported_at IS NOT NULL')
    original={'id':'P:legacy','event_definition_id':'broad','validation_status':'valid',
              'semantic_relationship':{'role':'performed','status':'supported','scope':{}},
              'case_map':{'map_sql':sql,'source_event_key_columns':['id'],'validation':{}}}
    graph['attribution_paths']=[original]
    result=_rebind(db,graph,group,target,(legacy,members))
    assert result is not None
    paths,owners,route=result
    assert len(owners['broad'])==2
    assert len(route['P:legacy'])==2
    assert all(p['semantic_relationship']['role']=='performed' for p in paths)
    recovered=Counter()
    for path in paths:
        recovered.update(db.execute(path['case_map']['map_sql']))
    assert recovered==Counter(db.execute(sql))
    assert len(recovered)==4
    graph['attribution_paths'][0]['base_path_id']='another path'
    assert _rebind(db,graph,group,target,(legacy,members)) is None


def test_known_compound_fk_qualifier_is_retained_and_revalidated():
    """PURPOSE: Preserve an evidenced related activity qualifier. INPUT: Independent DB/FK. OUTPUT: Assertions."""
    db=source_database()
    db.executescript("""
        CREATE TABLE line_directory (plant TEXT, line TEXT, task TEXT, PRIMARY KEY(plant,line));
        INSERT INTO line_directory VALUES ('A','L1','assembly'),('I','L2','inspection'),('I','L3','inspection');
        CREATE TABLE linkage (id TEXT PRIMARY KEY, operation TEXT, line TEXT, reported_at TEXT,
                              FOREIGN KEY (operation,line) REFERENCES line_directory (plant,line));
        INSERT INTO linkage SELECT id,operation,line,reported_at FROM operations;
    """)
    old=[legacy_definition('broad','reported_at'),legacy_definition('A','reported_at','A'),
         legacy_definition('I','reported_at','I')]
    qualifier={'kind':'related_value','column':'task','value':'assembly',
               'joins':[{'left_table':'linkage','right_table':'line_directory','left_columns':['operation','line'],
                         'right_columns':['plant','line'],'direction':'child_to_parent','declared':True}]}
    old[1]['documented_source_conditions']=[qualifier]
    old[1]['activity_label']='Assembly operation reported'
    old[1]['activity_semantics']={'status':'supported','citations':['DD operation catalog']}
    for ed in old:
        ed['source_table']='linkage'
    graph=public_context()
    for r in [*graph['data_dictionary']['columns'], *graph['carrier_timestamp_matrix']]:
        r['table']='linkage'
    domain,group=next(iter(occurrence_domains(old)[0].items()))
    candidates,_,partitions=_plan(db,domain,group,graph,{})
    qualified=next(ed for ed in candidates if ed['activity_label']=='Assembly operation reported')
    assert qualifier in qualified['documented_source_conditions']
    assert {len(p) for p in partitions}=={1,2}
    db.execute("DELETE FROM line_directory WHERE task='assembly'")
    assert _plan(db,domain,group,graph,{}) is None


def test_renaming_timestamp_unit_cannot_hide_duplicate_physical_ownership():
    """PURPOSE: Group aliases by physical clock. INPUT: Two same-clock EDs with different TS IDs. OUTPUT: One overlap."""
    db=source_database()
    first=legacy_definition('first','started_at','A')
    alias=legacy_definition('alias','started_at','A')
    alias['ts_id']='TS:operations.started_clock_alias'
    domains,_=occurrence_domains([first,alias])
    domain,definitions=next(iter(domains.items()))
    assert len(domains)==1
    receipt=summarize_sources(db,domain,definitions,eligible='s0.started_at IS NOT NULL')
    assert receipt['counts']['conflict']==1


def test_native_unresolved_code_is_reported_as_missing_while_cited_owners_keep_paths(tmp_path):
    """PURPOSE: Verify cold canonical-first linkage on unresolved and verified codes.
    INPUT: Independent seeded SQLite and public DD. OUTPUT: Two active typed owners and true Missing counts.
    """
    from examples.run import ExampleClient
    from nl2eventlog.common.artifacts import write
    from nl2eventlog.step1_understand.eeg_configuration import DbuConfig
    from nl2eventlog.step1_understand.pipeline import build_evidence_graph
    from nl2eventlog.step1_understand.project_runtime_evidence_graph import to_runtime_graph

    path=tmp_path/'source.sqlite'
    dd=tmp_path/'dictionary.json'
    db=sqlite3.connect(path)
    db.executescript("""
       CREATE TABLE procedures(id INTEGER PRIMARY KEY, activity_code TEXT, happened_at TEXT);
       INSERT INTO procedures VALUES (1,'T','2025-04-01 07:00:00'), (2,'S','2025-04-01 07:00:00'),
          (3,'U','2025-04-01 07:00:00'), (4,'S',NULL);
    """)
    db.close()
    write(dd,{'procedures':{'description':'One row per work procedure.',
        'columns':{'id':{'description':'Unique key.'},
                   'activity_code':{'description':'Code for the actual work activity.',
                                    'code_meanings':{'T':'Testing','S':'Sampling'}},
                   'happened_at':{'description':'Actual work activity completion time.'}}}})
    config=DbuConfig(repair=False,semantic_signatures=False,activity_semantic_review_budget=0)
    native=build_evidence_graph(path,dd,config,ExampleClient())
    runtime=to_runtime_graph(native,path)
    receipt,=runtime['occurrence_ownership']['domains']
    assert receipt['after']['valid']==3
    assert receipt['after']['missing']==1
    assert receipt['after']['unique']==2
    active={ed['id'] for ed in runtime['event_definitions'] if ed['extraction_status']=='executable'}
    assert len(active)==2
    assert {p['event_definition_id'] for p in runtime['attribution_paths']
            if p['validation_status']=='valid'} == active



def test_recovered_documented_clock_projects_valid_retrieval_citations():
    """PURPOSE: Preserve the unchanged Step 2 evidence wire format.
    INPUT: Independently documented posting with no saved ED. OUTPUT: Cited native label and structured evidence.
    """
    from nl2eventlog.step1_understand.native_canonical_construction import _recover_documented_occurrence

    unit={'table':'operations','ts_id':'TS:operations.posted_at','columns':['posted_at']}
    dd={'id':'C:operations.posted_at','definition':'When the accounting entry was posted.'}
    recovered=_recover_documented_occurrence([],unit,['id'],dd)
    assert recovered['activity_label']=='Accounting entry posted'
    assert recovered['activity_semantics']['citations']==[{'evidence_id':dd['id'],'quote':dd['definition']}]
