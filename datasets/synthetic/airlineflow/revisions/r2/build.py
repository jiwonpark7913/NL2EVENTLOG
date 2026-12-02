#!/usr/bin/env python3
"""Build candidate Gold in a NEW directory. Read-only source SQLite. No model calls."""
import argparse, csv, hashlib, json, sqlite3
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PANEL = json.loads((HERE / "panel.json").read_text())
def digest(path, algo="sha256"):
    return hashlib.new(algo, path.read_bytes()).hexdigest()
def git_blob(path):
    data = path.read_bytes()
    return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()
def read_csv(path):
    with path.open(newline="", encoding="utf-8-sig") as f:
        return Counter((r["case_id"], r["activity"], r["timestamp"]) for r in csv.DictReader(f))
def sql_rows(con, sql):
    cur = con.execute(sql)
    assert [x[0] for x in cur.description] == ["case_id","activity","timestamp"]
    rows = list(cur)
    assert all(len(r)==3 and all(isinstance(x,str) and x for x in r) for r in rows)
    return Counter(rows)
def independent(con, q):
    # Reconstruct with explicit Python dictionary traversals, not the Gold SQL.
    bag = q["source_kind"] == "bag"
    def mapping(table, key, value):
        pairs=list(con.execute(f"SELECT {key}, {value} FROM {table}"))
        out=dict(pairs)
        assert len(out)==len(pairs), (table,key,"nonunique")
        return out
    intermediate = mapping("bag_legs" if bag else "security_visits",
                           "bag_leg_id" if bag else "visit_id","leg_id")
    key=q["terminal_key"]
    if key=="airline_id":
        leg=mapping("passenger_legs","leg_id","flight_id")
        dispatch=mapping("flight_dispatch","flight_id","tail_id")
        terminal=mapping("aircraft","tail_id","airline_id")
        valid={r[0] for r in con.execute("SELECT airline_id FROM airlines")}
        def case(k): return terminal[dispatch[leg[intermediate[k]]]]
    else:
        leg=mapping("passenger_legs","leg_id","ticket_id")
        terminal=mapping("tickets","ticket_id",key)
        target="bookings" if key=="booking_id" else "passengers"
        valid={r[0] for r in con.execute(f"SELECT {key} FROM {target}")}
        def case(k): return terminal[leg[intermediate[k]]]
    codes={"B101":"Bag Accepted","B204":"Bag Loaded"} if bag else {"Q":"Queue Entry","S":"Screening Start","C":"Screening Complete"}
    source=("SELECT bag_leg_id,scan_code,scanned_at FROM bag_scans" if bag else
            "SELECT visit_id,point,observed_at FROM security_events")
    out=Counter()
    for k,c,ts in con.execute(source):
        if c in codes:
            entity=case(k)
            assert entity in valid and ts
            out[(entity,codes[c],ts)]+=1
    return out

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--output",type=Path,required=True)
    args=ap.parse_args()
    if args.output.exists(): raise SystemExit("Output must be new; no overwrite")
    manifests={x["variant_id"]:x for x in json.loads((ROOT/"evaluation/variant_manifest.json").read_text())}
    standards={x["variant_id"]:x for x in json.loads((ROOT/"evaluation/dictionary_review/standard_manifest.json").read_text())["variants"]}
    con={}; inputs={}
    for v in ["l15","l20"]:
        m=manifests[v]; d=ROOT/m["database_path"]
        dd=ROOT/standards[v]["standard_path"]
        assert digest(d)==m["database_sha256"], (v,"DB checksum mismatch")
        assert git_blob(dd)==standards[v]["standard_git_blob_sha"], (v,"DD checksum mismatch")
        con[v]=sqlite3.connect(d.resolve().as_uri()+"?mode=ro",uri=True)
        assert con[v].execute("PRAGMA integrity_check").fetchall()==[("ok",)]
        assert not con[v].execute("PRAGMA foreign_key_check").fetchall()
        inputs[v]={"database_sha256":digest(d),"standard_dictionary_sha256":digest(dd)}
    panel=PANEL["main_panel"]+PANEL["supplementary_l20"]
    byid={q["question_id"]:q for q in panel}
    cache={}; results=[]
    for q in panel:
        ref=q["gold_ref"]; v=q["db_variant"]; k=(v,ref)
        if k not in cache:
            source=byid.get(ref)
            if (HERE/"gold"/ref/"gold.sql").exists():
                assert source is not None
                sql=(HERE/"gold"/ref/"gold.sql").read_text()
                actual=sql_rows(con[v],sql)
                assert actual==independent(con[v],source), (ref,"independent mismatch")
                assert sum(actual.values())==source["expected_event_count"], (ref,"unexpected event count")
            else:
                sql=(ROOT/"gold"/ref/"gold.sql").read_text()
                actual=sql_rows(con[v],sql)
                assert actual==read_csv(ROOT/"gold"/ref/"events.csv"), (ref,"legacy replay mismatch")
            cache[k]=actual
        actual=cache[k]
        assert set(a for _,a,_ in actual)==set(q["activities"]), (q["question_id"],"activity mismatch")
        results.append({"question_id":q["question_id"],"gold_ref":ref,"gold_group":q["gold_group"],"db_variant":v,"case_count":len({c for c,_,_ in actual}),"event_count":sum(actual.values()),"duplicate_rows":sum(n-1 for n in actual.values()),"technical_status":"PASS","semantic_status":"PENDING"})
    args.output.mkdir(parents=True,exist_ok=False)
    for (v,ref),events in cache.items():
        dst=args.output/"gold"/v/ref/"events.csv"; dst.parent.mkdir(parents=True)
        with dst.open("w",newline="",encoding="utf-8") as f:
            w=csv.writer(f);w.writerow(["case_id","activity","timestamp"])
            for row,n in sorted(events.items()):w.writerows([row]*n)
    for record in results:
        dst=args.output/"gold"/record["db_variant"]/record["gold_ref"]/"events.csv"
        record["gold_csv_sha256"]=digest(dst)
        record["gold_csv"]=str(dst.relative_to(args.output))
    (args.output/"technical_receipt.json").write_text(json.dumps({"status":"TECHNICAL_PASS_ONLY","inputs":inputs,"results":results},indent=2)+"\n")
    for name in ["model_questions_test_candidate.jsonl","model_questions_l20_supplementary.jsonl"]:
        (args.output/name).write_bytes((HERE/name).read_bytes())
    print("Technical pass:",len(results),"candidate requests;",len(cache),"reference logs. Semantic review pending.")
if __name__=="__main__":main()
