"""Restore and verify the exact frozen public AutomotiveFlow input files."""
import gzip, hashlib, json
from pathlib import Path

root = Path(__file__).resolve().parent
m = json.loads((root / "release.json").read_text(encoding="utf-8"))
sha = lambda b: hashlib.sha256(b).hexdigest()
d = m["database_distribution"]
compressed = (root / d["github_path"]).read_bytes()
if sha(compressed) != d["compressed_sha256"] or len(compressed) != d["compressed_bytes"]:
    raise SystemExit("Compressed database fingerprint mismatch")
raw = gzip.decompress(compressed)
if sha(raw) != d["restored_sha256"] or len(raw) != d["restored_bytes"]:
    raise SystemExit("Restored database fingerprint mismatch")
dest = root / d["restored_path"]
if dest.exists() and dest.read_bytes() != raw:
    raise SystemExit("Existing database differs; refusing to overwrite")
for name, expected in m["model_files_sha256"].items():
    actual = raw if name == d["restored_path"] else (root / name).read_bytes()
    if sha(actual) != expected:
        raise SystemExit("Model input fingerprint mismatch: " + name)
dest.write_bytes(raw)
print("Verified all 7 frozen model inputs; SQLite restored to", dest)
