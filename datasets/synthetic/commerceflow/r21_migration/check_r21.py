import csv,sqlite3,json,collections as C,re,sys,hashlib
from pathlib import Path
src,design,out=map(Path,sys.argv[1:4]);out.mkdir(exist_ok=True,parents=True)
m=C.defaultdict(dict)
for r in csv.DictReader((design/'R21_column_mapping.csv').open()):m[r['table']][r['R20_column']]=r['R21_column']
a={('payment','order_id'):('orders','order_id','order_no'),('shipment_history','shipment_id'):('shipment','shipment_id','shipment_no')}
schema={t['table']:t['ddl'] for t in json.loads((design/'R21_design.json').read_text())['schema']}
def col(t,k):return m[t].get(k,k)
def rewrite(q):
 aliases={x:t for t,x in re.findall(r'\b(?:FROM|JOIN)\s+(\w+)\s+(\w+)',q,re.I)}
 def eq(z):
  x,k,y,j=z.groups();t,u=aliases.get(x,x),aliases.get(y,y)
  if (t,k) in a and a[t,k][:2]==(u,j):j=a[t,k][2]
  elif (u,j) in a and a[u,j][:2]==(t,k):k=a[u,j][2]
  return f'{x}.{k}={y}.{j}'
 q=re.sub(r'\b(\w+)\.(\w+)\s*=\s*(\w+)\.(\w+)\b',eq,q)
 return re.sub(r'\b(\w+)\.(\w+)\b',lambda z:z[1]+'.'+col(aliases.get(z[1],z[1]),z[2]),q)
reports=[];dbs={}
for level in ['L05','L10','L15','L20']:
 old=sqlite3.connect(src/'databases'/level/'database.sqlite');p=out/level;p.mkdir(exist_ok=True);f=p/'database.sqlite';f.unlink(missing_ok=True);new=sqlite3.connect(f)
 tables=[t for t, in old.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY rowid")];mapping={key:dict(old.execute(f'SELECT {pk},{ak} FROM {par}')) for key,(par,pk,ak) in a.items() if key[0] in tables};reverse={k:{v:i for i,v in d.items()} for k,d in mapping.items()};new.executescript(';\n'.join(schema[t] for t in tables)+';');rows=0
 for t in tables:
  cs=[r[1] for r in old.execute(f'PRAGMA table_info({t})')];orig=old.execute(f'SELECT * FROM {t}').fetchall();rows+=len(orig);data=[tuple(mapping[t,k][v] if (t,k) in mapping and v is not None else v for k,v in zip(cs,r)) for r in orig];new.executemany(f'INSERT INTO {t} VALUES ({",".join("?" for k in cs)})',data);back=[tuple(reverse[t,k][v] if (t,k) in reverse and v is not None else v for k,v in zip(cs,r)) for r in new.execute(f'SELECT * FROM {t}')];assert C.Counter(orig)==C.Counter(back),(level,t)
 new.commit();assert new.execute('PRAGMA integrity_check').fetchall()==[('ok',)];assert not new.execute('PRAGMA foreign_key_check').fetchall();(p/'schema.sql').write_text(';\n'.join(schema[t] for t in tables)+';\n')
 dd=json.loads((src/'databases'/level/'data_dictionary_standard.json').read_text())
 for t,e in dd.items():
  d={}
  for k,v in e['columns'].items():
   v=dict(v);v['declaration']=re.sub(r'REFERENCES\s+(\w+)\((\w+)\)',lambda z:f'REFERENCES {z[1]}({col(z[1],z[2])})',v['declaration']);v['description']=re.sub(r'\b(\w+)\.(\w+)\b',lambda z:z[1]+'.'+col(z[1],z[2]),v['description'])
   if (t,k) in a:par,pk,ak=a[t,k];v['declaration']=f'TEXT NOT NULL REFERENCES {par}({ak})';v['description']=f'Business reference to {par}.{ak}, a unique alternate identifier.'
   d[col(t,k)]=v
  e['columns']=d
 (p/'data_dictionary_standard.json').write_text(json.dumps(dd,ensure_ascii=False,indent=2)+'\n');mem=sqlite3.connect(':memory:');new.backup(mem);new.close();old.close()
 for t in tables:
  for fk in mem.execute(f'PRAGMA foreign_key_list({t})'):mem.execute(f'CREATE INDEX IF NOT EXISTS ix_{t}_{fk[3]} ON {t}({fk[3]})')
 dbs[level]=mem;reports.append(dict(level=level,rows=rows,tables=len(tables),renames=sum(len(m[t]) for t in tables),alternate_fks=len(mapping),fk_violations=0,roundtrip='PASS',integrity='PASS',db_sha256=hashlib.sha256(f.read_bytes()).hexdigest()));print(reports[-1],flush=True)
(out/'db_validation.json').write_text(json.dumps(reports,indent=2)+'\n')
receipts=[];goldout=out/'reference_sql';goldout.mkdir(exist_ok=True)
manifest=json.loads((src/'gold_manifest.json').read_text());queries={}
for r in manifest:
 sid,l=r['scenario_id'],r['level'];base=src/'draft_gold'/sid
 if sid not in queries:
  spec=json.loads((base/'reference_extraction_spec.json').read_text());bs=[]
  for b in spec['event_bindings']:
   q=rewrite(b['probe_sql']);lit=lambda x:"'"+x.replace("'","''")+"'";bs.append(f"SELECT case_key AS case_id, {lit(b['activity'])} AS activity, occurred_at AS timestamp, {lit(b['source'])} AS source_table, source_key, {lit(col(b['source'],b['source_pk']))} AS source_key_column, {lit(b['timestamp'])} AS timestamp_unit FROM ({q})")
  q='\nUNION ALL\n'.join(bs)+'\nORDER BY case_id,timestamp,source_table,source_key,timestamp_unit,activity';queries[sid]=q;(goldout/f'{sid}_witness.sql').write_text(q+';\n');(goldout/f'{sid}_log.sql').write_text('SELECT case_id,activity,timestamp FROM (\n'+q+'\n);\n')
 expected=C.Counter()
 with (base/l/'witness.csv').open(newline='',encoding='utf-8-sig') as f:
  reader=csv.reader(f);next(reader)
  for row in reader:row[5]=col(row[3],row[5]);expected[tuple(row)]+=1
 actual=C.Counter(tuple(str(v) for v in z) for z in dbs[l].execute(queries[sid]));assert actual==expected,(sid,l,'witness')
 with (base/l/'event_log.csv').open(newline='',encoding='utf-8-sig') as f:reader=csv.reader(f);next(reader);gold=C.Counter(map(tuple,reader))
 log=C.Counter()
 for key,n in actual.items():log[key[:3]]+=n
 assert log==gold,(sid,l,'gold');receipts.append(dict(scenario_id=sid,level=l,events=sum(actual.values()),witness='PASS',gold='PASS'))
 with (out/'replay.json').open('w') as f:json.dump(receipts,f,indent=2)
 if len(receipts)%10==0:print('REPLAY',len(receipts),flush=True)
print('DONE',len(receipts),sum(r['events'] for r in receipts),flush=True)
