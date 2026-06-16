"""
tests/test_retrieval_smoke.py

Smoke test esteso del retriever per Sprint 2 / pre-Sprint 3.

Changelog v5:
- compatibile con esecuzione da root o da tests/;
- usa 10 query di stress test;
- salva il report su file di testo invece di stampare tutto a schermo;
- mantiene controlli su k=4, campi minimi e ordinamento score.
"""

from __future__ import annotations

from pathlib import Path
import sys
import traceback
from typing import Any, Dict, List


def find_project_root(start: Path) -> Path:
    current = start.resolve()
    for candidate in [current, *current.parents]:
        if (candidate / "app").exists() and (candidate / "tests").exists() and (candidate / "requirements.txt").exists():
            return candidate
    raise RuntimeError("Root progetto non trovata.")


PROJECT_ROOT = find_project_root(Path(__file__).resolve().parent)
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

OUTPUT_DIR = PROJECT_ROOT / "output"
OUTPUT_DIR.mkdir(exist_ok=True)
REPORT_FILE = OUTPUT_DIR / "retrieval_smoke_report.txt"

QUERIES = [
    "terms and definitions",
    "security functional requirements",
    "security assurance requirements",
    "attack potential",
    "threat agent",
    "TOE type",
    "security problem definition",
    "evaluation assurance level",
    "protection profile",
    "residual vulnerability",
]

REQUIRED_FIELDS = ["chunk_id", "title", "text", "score"]


def short(text: str, limit: int = 300) -> str:
    compact = (text or "").replace("\n", " ").strip()
    return compact[:limit] + ("..." if len(compact) > limit else "")


def validate_hit(hit: Dict[str, Any]) -> List[str]:
    errors: List[str] = []
    if not isinstance(hit, dict):
        errors.append(f"il risultato non è un dict ma {type(hit).__name__}")
        return errors
    for field in REQUIRED_FIELDS:
        if field not in hit:
            errors.append(f"campo mancante: {field}")
    return errors


def run_test() -> int:
    try:
        from app.services.retriever import retrieve_chunks
    except Exception as exc:
        REPORT_FILE.write_text(f"ERRORE_IMPORT\nDettaglio: {exc}\n{traceback.format_exc()}", encoding="utf-8")
        return 1

    overall_ok = True
    lines: List[str] = []
    lines.append(f"PROJECT_ROOT: {PROJECT_ROOT}")

    for query in QUERIES:
        lines.append("\n" + "=" * 80)
        lines.append(f"QUERY: {query}")
        lines.append("=" * 80)

        try:
            results = retrieve_chunks(query, limit=4)
        except Exception as exc:
            overall_ok = False
            lines.append(f"ERRORE_RETRIEVAL: {exc}")
            lines.append(traceback.format_exc())
            continue

        if not isinstance(results, list):
            overall_ok = False
            lines.append(f"FAIL: retrieve_chunks() ha restituito {type(results).__name__}, attesa list")
            continue

        lines.append(f"Numero risultati: {len(results)}")

        if len(results) == 0:
            overall_ok = False
            lines.append("FAIL: nessun risultato restituito")
            continue

        if len(results) != 4:
            overall_ok = False
            lines.append(f"ATTENZIONE: risultati restituiti = {len(results)}; atteso k=4")
        else:
            lines.append("OK: k=4 rispettato")

        previous_score = None
        for index, hit in enumerate(results, start=1):
            lines.append(f"\n--- Result {index} ---")
            errors = validate_hit(hit)
            if errors:
                overall_ok = False
                for error in errors:
                    lines.append(f"FAIL: {error}")
            else:
                lines.append("OK: campi presenti")
            score = hit.get("score")
            lines.append(f"score: {score}")
            lines.append(f"chunk_id: {hit.get('chunk_id')}")
            lines.append(f"title: {hit.get('title')}")
            lines.append(f"query_type: {hit.get('query_type')}")
            lines.append(f"matched_query_variant: {hit.get('matched_query_variant')}")
            lines.append(f"retrieval_weak: {hit.get('retrieval_weak')}")
            lines.append(f"text: {short(hit.get('text', ''))}")
            if previous_score is not None and isinstance(score, (int, float)) and score > previous_score:
                lines.append("ATTENZIONE: score non ordinato in modo decrescente")
            previous_score = score

    lines.append("\n" + "=" * 80)
    if overall_ok:
        lines.append("ESITO FINALE: OK - retrieval smoke test completato")
    else:
        lines.append("ESITO FINALE: KO/PARZIALE - correggere i punti segnalati")

    REPORT_FILE.write_text("\n".join(lines), encoding="utf-8")
    return 0 if overall_ok else 2


if __name__ == "__main__":
    raise SystemExit(run_test())
