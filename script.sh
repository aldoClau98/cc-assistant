set -euo pipefail

echo "== CC assistant pipeline test: load_documents -> normalize_text -> chunker =="

PROJECT_ROOT="$(pwd)"

LOAD_SCRIPT="app/ingestion/load_documents.py"
NORMALIZE_SCRIPT="app/ingestion/normalize_text.py"
CHUNKER_SCRIPT="app/ingestion/chunker.py"

RAW_PDF="data/raw/cc_2022/CC2022PART1R1.pdf"
LOADED_JSON="data/processed/documents/loaded_documents.json"
NORMALIZED_JSON="data/processed/normalized/normalized_documents.json"
CHUNKS_JSON="data/processed/chunks/chunks.json"

echo
echo "[1/8] Verifica file e cartelle attese..."
test -f "$LOAD_SCRIPT"
test -f "$NORMALIZE_SCRIPT"
test -f "$CHUNKER_SCRIPT"
test -f "$RAW_PDF"

echo "OK - script e PDF trovati."

echo
echo "[2/8] Pulizia output precedenti..."
rm -f "$LOADED_JSON" "$NORMALIZED_JSON" "$CHUNKS_JSON"

echo
echo "[3/8] Esecuzione load_documents.py..."
python3 "$LOAD_SCRIPT"

echo
echo "[4/8] Verifica output load_documents..."
test -f "$LOADED_JSON"
python3 - <<'PY'
import json
from pathlib import Path

path = Path("data/processed/documents/loaded_documents.json")
docs = json.loads(path.read_text(encoding="utf-8"))

print(f"loaded_documents.json presente: {path.exists()}")
print(f"numero documenti caricati: {len(docs)}")

if not docs:
    raise SystemExit("ERRORE: loaded_documents.json è vuoto")

doc = docs[0]
print("chiavi primo documento:", sorted(doc.keys()))
print("title:", doc.get("title"))
print("filename:", doc.get("filename"))
print("doc_id:", doc.get("doc_id"))
print("source_path:", doc.get("source_path"))
print("text length:", len(doc.get("text", "")))

if not doc.get("text", "").strip():
    raise SystemExit("ERRORE: il testo del primo documento è vuoto")
PY

echo
echo "[5/8] Esecuzione normalize_text.py..."
python "$NORMALIZE_SCRIPT"

echo
echo "[6/8] Verifica output normalize_text..."
test -f "$NORMALIZED_JSON"
python3 - <<'PY'
import json
from pathlib import Path

path = Path("data/processed/normalized/normalized_documents.json")
docs = json.loads(path.read_text(encoding="utf-8"))

print(f"normalized_documents.json presente: {path.exists()}")
print(f"numero documenti normalizzati: {len(docs)}")

if not docs:
    raise SystemExit("ERRORE: normalized_documents.json è vuoto")

doc = docs[0]
text = doc.get("text", "")
metadata = doc.get("metadata", {})

print("title:", doc.get("title"))
print("doc_id:", doc.get("doc_id"))
print("text length:", len(text))
print("metadata:", metadata)

if not text.strip():
    raise SystemExit("ERRORE: il testo normalizzato è vuoto")

if "normalization_profile" not in metadata:
    raise SystemExit("ERRORE: manca normalization_profile nei metadata")

if "start_anchor" not in metadata:
    raise SystemExit("ERRORE: manca start_anchor nei metadata")

print("inizio testo normalizzato:", repr(text[:120]))
PY

echo
echo "[7/8] Esecuzione chunker.py..."
python3  "$CHUNKER_SCRIPT"

echo
echo "[8/8] Verifica output chunker..."
test -f "$CHUNKS_JSON"
python3 - <<'PY'
import json
from pathlib import Path

MAX_CHUNK_CHARS = 1800
MIN_CHUNK_CHARS = 400

path = Path("data/processed/chunks/chunks.json")
chunks = json.loads(path.read_text(encoding="utf-8"))

print(f"chunks.json presente: {path.exists()}")
print(f"numero chunk: {len(chunks)}")

if not chunks:
    raise SystemExit("ERRORE: chunks.json è vuoto")

lengths = [len(c.get("text", "")) for c in chunks]
chunk_ids = [c.get("chunk_id") for c in chunks]

print(f"min chars: {min(lengths)}")
print(f"max chars: {max(lengths)}")
print(f"avg chars: {sum(lengths) / len(lengths):.1f}")

oversize = [c["chunk_id"] for c in chunks if len(c.get("text", "")) > MAX_CHUNK_CHARS]
empty = [c["chunk_id"] for c in chunks if not c.get("text", "").strip()]
duplicates = sorted({cid for cid in chunk_ids if chunk_ids.count(cid) > 1})

small_non_final = []
for i, chunk in enumerate(chunks[:-1]):
    if len(chunk.get("text", "")) < MIN_CHUNK_CHARS:
        small_non_final.append(chunk["chunk_id"])

print(f"chunk oversize (> {MAX_CHUNK_CHARS}): {len(oversize)}")
print(f"chunk vuoti: {len(empty)}")
print(f"chunk_id duplicati: {len(duplicates)}")
print(f"chunk piccoli non finali (< {MIN_CHUNK_CHARS}): {len(small_non_final)}")

if oversize:
    print("ESEMPI oversize:", oversize[:10])

if empty:
    print("ESEMPI vuoti:", empty[:10])

if duplicates:
    print("DUPLICATI:", duplicates[:10])

if small_non_final:
    print("ESEMPI piccoli non finali:", small_non_final[:10])

first = chunks[0]
print("primo chunk_id:", first.get("chunk_id"))
print("primo chunk chars:", len(first.get("text", "")))
print("prima preview:", repr(first.get("text", "")[:200]))

if oversize:
    raise SystemExit("ERRORE: trovati chunk oversize")

if empty:
    raise SystemExit("ERRORE: trovati chunk vuoti")

if duplicates:
    raise SystemExit("ERRORE: trovati chunk_id duplicati")

print("Pipeline OK: load_documents, normalize_text e chunker completati con verifiche superate.")
PY

echo
echo "== Test completato con successo =="
