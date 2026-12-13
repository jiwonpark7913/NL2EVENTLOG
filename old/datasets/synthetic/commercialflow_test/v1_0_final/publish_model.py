#!/usr/bin/env python3
"""Stage only the exact frozen public model package. Does not push or start evaluation."""
import argparse, hashlib, json, zipfile
from pathlib import Path
root = Path(__file__).resolve().parent
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("archive", type=Path)
args = parser.parse_args()
m = json.loads((root/"release.json").read_text())
a = m["model_archive"]
def sha(b): return hashlib.sha256(b).hexdigest()
raw = args.archive.read_bytes()
if len(raw) != a["bytes"] or sha(raw) != a["sha256"]:
    raise SystemExit("Frozen archive fingerprint mismatch; stop.")
expected = m["model_files_sha256"]
with zipfile.ZipFile(args.archive) as z:
    files = [x.filename for x in z.infolist() if not x.is_dir()]
    if len(files) != len(expected) or set(files) != set(expected):
        raise SystemExit("Unexpected archive file membership; stop.")
    payload = {k:z.read(k) for k in expected}
if any(sha(payload[k]) != expected[k] for k in expected):
    raise SystemExit("Frozen model-file fingerprint mismatch; stop.")
for k,b in payload.items():
    dest = root/k
    if not dest.resolve().is_relative_to(root.resolve()):
        raise SystemExit("Unsafe destination; stop.")
    if dest.exists() and sha(dest.read_bytes()) != expected[k]:
        raise SystemExit("Existing file differs: "+k)
for k,b in payload.items():
    dest = root/k
    dest.parent.mkdir(parents=True,exist_ok=True)
    dest.write_bytes(b)
assert all(sha((root/k).read_bytes())==h for k,h in expected.items())
m["publication"]={"status":"MODEL_BYTES_STAGED_VERIFY_REMOTE_AFTER_PUSH","required_model_directory":"model/"}
m["status"]="CONTENT_FROZEN_BY_USER_DIRECTION_MODEL_BYTES_STAGED"
(root/"release.json").write_text(json.dumps(m,indent=2)+"\n")
p=root/"README.md"
s=p.read_text().replace("**Publication status: registration metadata only. Model file upload is pending.**","**Publication status: verified model files staged; confirm their presence and hashes on the pinned remote commit after push.**")
p.write_text(s)
print(f"Staged {len(expected)} exact public files. Commit and push this directory, then verify the remote commit. Evaluator package remains private. Official evaluation readiness is unchanged.")
