"""Stage the exact RC3.8 public archive; never stage evaluator files."""
import hashlib, json, pathlib, sys, zipfile
root = pathlib.Path(__file__).resolve().parent
m = json.loads((root / "release.json").read_text())
raw = pathlib.Path(sys.argv[1]).read_bytes()
sha = lambda b: hashlib.sha256(b).hexdigest()
if len(raw) != m["archive"]["bytes"] or sha(raw) != m["archive"]["sha256"]:
    raise SystemExit("Archive fingerprint mismatch")
with zipfile.ZipFile(sys.argv[1]) as z:
    payload = {n: z.read(n) for n in z.namelist() if not n.endswith("/")}
    for n in payload:
        if not (root/n).resolve().is_relative_to(root) or not (n in ("README.md","SHA256SUMS.txt") or n.startswith(("model_facing/","queries/","erd/"))):
            raise SystemExit("Unexpected path: " + n)
    for n,h in m["model_files_sha256"].items():
        if sha(payload[n]) != h: raise SystemExit("File hash mismatch: " + n)
    for n,b in payload.items():
        dst = root/n
        dst.parent.mkdir(parents=True,exist_ok=True)
        # Keep newer repository-authored documentation; model inputs always use exact frozen bytes.
        if n not in m["model_files_sha256"] and dst.exists() and n != "SHA256SUMS.txt":
            continue
        dst.write_bytes(b)
m["publication"] = "EXACT_PUBLIC_FILES_STAGED_VERIFY_REMOTE_AFTER_PUSH"
(root/"release.json").write_text(json.dumps(m,indent=2)+"\n")
print("Public archive staged; commit and push this directory and verify remote hashes. No evaluator files.")
