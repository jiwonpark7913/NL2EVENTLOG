#!/usr/bin/env python3
"""Read-only technical preflight. It cannot certify semantic release approval."""
import argparse
import csv
import hashlib
import json
import sqlite3
from collections import Counter, defaultdict
from pathlib import Path

def ident(name):
    return '"' + name.replace('"', '""') + '"'

def columns(conn):
    tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
    return {t: {r[1]: tuple(r[2:]) for r in conn.execute('PRAGMA table_xinfo(' + ident(t) + ')')} for t in tables}

def run(root):
    results = []
    def check(name, ok, evidence):
        results.append(dict(check=name,status='PASS' if ok else 'FAIL',evidence=evidence))
    def load(p):
        return json.loads(p.read_text(encoding='utf-8-sig'))
    try:
        m=load(root/'release.json')
        hashes=m['model_files_sha256']
        if not hashes or not all(isinstance(v,str) and len(v)==64 for v in hashes.values()):
            raise ValueError('Invalid file hashes')
    except (OSError,ValueError,KeyError,TypeError) as e:
        check('manifest',False,str(e))
        return results
    verified={}
    for rel,expected in hashes.items():
        p=root/rel
        if not p.resolve().is_relative_to(root.resolve()):
            check('hash:'+rel,False,'Outside input directory')
            continue
        actual=None
        if p.is_file():
            with p.open('rb') as f:
                actual=hashlib.file_digest(f,'sha256').hexdigest()
        verified[rel]=actual==expected
        check('hash:'+rel,verified[rel],dict(expected=expected,actual=actual))
    def find(suffix):
        matches=[rel for rel in hashes if rel.endswith(suffix)]
        if len(matches)!=1 or not verified.get(matches[0],False):
            raise ValueError('Missing, ambiguous, or unverified '+suffix)
        return root/matches[0]
    try:
        with find('.csv').open(encoding='utf-8-sig',newline='') as f:
            reader=csv.DictReader(f)
            if reader.fieldnames!=['variant_id','query_type','query']:
                raise ValueError('Unexpected CSV header')
            rows=list(reader)
        ids=[]; groups=defaultdict(list); modes=Counter()
        for r in rows:
            sid,sep,mode=r['variant_id'].rpartition('-')
            if None in r or not sep or not sid or mode not in {'EE','EI','IE'} or mode!=r['query_type'] or not r['query'].strip():
                raise ValueError('Malformed question row')
            ids.append(r['variant_id']); groups[sid].append(mode); modes[mode]+=1
        observed=dict(requests=len(rows),scenario_id_prefixes=len(groups),modes=dict(modes))
        check('question_structure',len(ids)==len(set(ids)) and all(len(v)==len(set(v)) and 'EE' in v for v in groups.values()),observed)
        check('manifest_question_counts',len(rows)==m['primary_requests'] and len(groups)==m['primary_scenarios'] and dict(modes)==m['query_modes'],observed)
        check('final_question_counts',len(rows)==100 and len(groups)==60 and dict(modes)=={'EE':60,'EI':20,'IE':20},observed)
    except (OSError,ValueError,KeyError,TypeError,AttributeError,csv.Error) as e:
        check('questions',False,str(e))
    try:
        db=find('/database.sqlite'); dd=load(find('/data_dictionary.json')); ddl=find('/schema.sql')
        with sqlite3.connect(db.resolve().as_uri()+'?mode=ro',uri=True) as conn, sqlite3.connect(':memory:') as declared:
            conn.execute('PRAGMA query_only=ON')
            integrity=conn.execute('PRAGMA integrity_check').fetchall()
            fk=conn.execute('PRAGMA foreign_key_check').fetchall()
            check('sqlite_integrity',integrity==[('ok',)] and not fk,dict(integrity=integrity[:10],fk_violations=len(fk)))
            declared.executescript(ddl.read_text(encoding='utf-8-sig'))
            a=columns(conn); b=columns(declared)
            check('schema_column_metadata',a==b,dict(db_tables=len(a),ddl_tables=len(b)))
            check('dictionary_coverage',set(dd)==set(a) and all(set(dd[t]['columns'])==set(a[t]) and all(v.get('description','').strip() for v in dd[t]['columns'].values()) for t in a),'Table/column coverage only; not semantic agreement')
            counts={t:conn.execute('SELECT COUNT(*) FROM '+ident(t)).fetchone()[0] for t in a}
            stats=dict(tables=len(a),columns=sum(map(len,a.values())),rows=sum(counts.values()),table_rows=counts)
            check('manifest_db_counts',all(stats[k]==m[k] for k in ('tables','columns','rows')),stats)
            for t,k in [('order_item','order_ref'),('payment','checkout_no'),('shipment_item','shipment_ref'),('return_item','request_ref'),('refund','refund_ref')]:
                if t not in a or k not in a[t]:
                    check('cardinality:'+t,False,'R23.5 relation absent; rebind explicitly for new schema')
                    continue
                sizes=[r[0] for r in conn.execute('SELECT COUNT(*) FROM '+ident(t)+' GROUP BY '+ident(k))]
                check('cardinality:'+t,bool(sizes) and max(sizes)>1,dict(represented_parents=len(sizes),parents_with_multiple_children=sum(n>1 for n in sizes),max_children=max(sizes,default=0)))
    except (OSError,ValueError,KeyError,TypeError,AttributeError,sqlite3.Error) as e:
        check('database_checks',False,str(e))
    check('final_semantic_release_gate',False,'Independent semantic, reference multiset, cross-review and human approval evidence is outside this preflight')
    return results

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    args=p.parse_args()
    results=run(args.root)
    print(json.dumps(dict(scope='technical preflight only',checks=results),indent=2,ensure_ascii=False))
    raise SystemExit(1 if any(r['status']=='FAIL' for r in results) else 0)
