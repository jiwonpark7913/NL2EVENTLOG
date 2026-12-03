"""Hash and persist public JSON artifacts."""

from hashlib import file_digest, sha256
from tempfile import NamedTemporaryFile
import json
from pathlib import Path


def read(path):
    """PURPOSE: Decode one JSON receipt. INPUT: Local path. OUTPUT: Parsed object."""
    return json.loads(path.read_text(encoding='utf-8'))

def digest(path):
    """PURPOSE: Check byte integrity. INPUT: Local path. OUTPUT: SHA-256 hex."""
    with path.open('rb') as file:
        return file_digest(file, 'sha256').hexdigest()

def value_digest(value):
    """PURPOSE: Bind one public study descriptor. INPUT: JSON object. OUTPUT: Canonical SHA-256."""
    return sha256(json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode()).hexdigest()

def write(path, value):
    """PURPOSE: Publish a complete receipt atomically. INPUT: Path and JSON object. OUTPUT: Local file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile('w', encoding='utf-8', dir=path.parent, delete=False) as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2)
        temp = Path(stream.name)
    try:
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)
