"""Verify the scoped Compact ET retry does not repeat unrelated path decisions."""

from copy import deepcopy
import json
from types import SimpleNamespace

from nl2eventlog.common.entity_event_review_wire import compact_inventory, focused_inventory
from nl2eventlog.common.event_definition_eligibility import review_inventory


def native_inventory():
    """PURPOSE: Represent an independent ET, two alternative EDs and two differently cited routes.
    INPUT: None. OUTPUT: Complete ED/Case route cards and local evidence.
    """
    common = {'id':'event_description','text':'A seal was replaced on the inspected container.'}
    left = {'id':'source_role','text':'The local inspection is held by the originating station.'}
    right = {'id':'destination_role','text':'The manifest is associated with the receiving station.'}
    return {'entity_type':{'id':'station','name':'Station'},'definitions':[
        {'id':'origin','dictionary':[common,left],'duplicate_dictionary':[common],
         'paths':[{'id':'p_left','joins':[{'left_columns':['origin_station']}],'dictionary':[common,left]}]},
        {'id':'destination','dictionary':[common,right],'duplicate_dictionary':[common],
         'paths':[{'id':'p_right','joins':[{'left_columns':['receiving_station']}],'dictionary':[common,right]}]},
    ]}


def test_focus_filters_only_path_dependencies_and_preserves_duplicate_targets():
    """PURPOSE: Reduce a retry input while preserving stable aliases and its evidence scope.
    INPUT: Complete ET with two paths, one requested path and a cross-split duplicate target.
    OUTPUT: Original unchanged, retained definitions, requested path, and only its path dependencies.
    """
    wire, _, _ = compact_inventory(native_inventory())
    original = deepcopy(wire)
    focus = focused_inventory(wire,{'definitions':[2],'paths':[2]})
    assert wire == original
    assert [(row['id'],[p['id'] for p in row['paths']]) for row in focus['definitions']] == [(1,[]),(2,[2])]
    assert list(focus['joins']) == [2]
    assert {row['text'] for row in focus['dictionary'].values()} == {
        'A seal was replaced on the inspected container.', 'The manifest is associated with the receiving station.'}


def test_split_retains_strict_coverage_and_nomination_across_parts():
    """PURPOSE: Invoke normal whole-ET review and a documented provider length stop.
    INPUT: One full and two disjoint focused responses, including a duplicate nominee in another part.
    OUTPUT: Equivalent complete native decisions with no coverage or role loss.
    """
    def client(stop_first):
        """PURPOSE: Provide one SDK-shaped complete or length-stopped reply. INPUT: Stop flag. OUTPUT: Fixture client."""
        requests = []
        def create(**options):
            """PURPOSE: Answer only supplied route IDs. INPUT: Current compact prompt. OUTPUT: Exact structural fixture reply."""
            packed = json.loads(options['messages'][1]['content'])
            requests.append(packed)
            if stop_first and len(requests)==1:
                return SimpleNamespace(choices=[SimpleNamespace(finish_reason='length')])
            definitions = [d['id'] for d in packed['definitions']]
            paths = [path for d in packed['definitions'] for path in d['paths']]
            focus = packed.get('focus',{'definitions': definitions,'paths':[p['id'] for p in paths]})
            assert {p['id'] for p in paths} == set(focus['paths'])
            reply = {'reviewed':focus['definitions'], 'paths':[
                {'id':p['id'],'status':'supported','role':'subject' if p['id']==1 else 'related',
                 'reason':'Public station relationship.','evidence':p['evidence']} for p in paths],
                'duplicates':[{'id':2,'of':1,'reason':'Same documented occurrence.','evidence':[1]}]
                if 2 in focus['definitions'] else []}
            return SimpleNamespace(choices=[SimpleNamespace(finish_reason='stop',
                    message=SimpleNamespace(content=json.dumps(reply),refusal=None))])
        return SimpleNamespace(requests=requests,chat=SimpleNamespace(completions=SimpleNamespace(create=create)))

    baseline, _ = review_inventory(native_inventory(),client(False),'fixture',{})
    splitter = client(True)
    scoped, audits = review_inventory(native_inventory(),splitter,'fixture',{})
    assert len(audits)==3 and audits[0]['output_limited']
    assert scoped == baseline
    assert sorted(path for request in splitter.requests[1:] for path in request['focus']['paths']) == [1,2]
