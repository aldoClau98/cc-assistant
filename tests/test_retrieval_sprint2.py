from pathlib import Path
import sys
import traceback

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

QUERIES = [
    "terms and definitions",
    "security functional requirements",
    "attack potential",
]

REQUIRED_FIELDS = ["chunk_id", "title", "text", "score"]


def short(text, limit=300):
    text = (text or "").replace("\n", " ").strip()
    return text[:limit] + ("..." if len(text) > limit else "")


def main():
    try:
        from app.services.retriever import retrieve_chunks
    except Exception as e:
        print("ERRORE_IMPORT")
        print("Non riesco a importare app.services.retriever.retrieve_chunks")
        print(f"Dettaglio: {e}")
        print("Suggerimento: esegui lo script dalla root del progetto.")
        traceback.print_exc()
        return 1

    overall_ok = True

    for query in QUERIES:
        print("\n" + "=" * 80)
        print(f"QUERY: {query}")
        print("=" * 80)

        try:
            results = retrieve_chunks(query)
        except TypeError:
            results = retrieve_chunks(query, k=4)
        except Exception as e:
            overall_ok = False
            print(f"ERRORE_RETRIEVAL: {e}")
            traceback.print_exc()
            continue

        if not isinstance(results, list):
            overall_ok = False
            print(f"FAIL: retrieve_chunks() non ha restituito una lista ma {type(results).__name__}")
            continue

        print(f"Numero risultati: {len(results)}")

        if len(results) == 0:
            overall_ok = False
            print("FAIL: nessun risultato restituito")
            continue

        if len(results) != 4:
            overall_ok = False
            print(f"ATTENZIONE: risultati restituiti = {len(results)}; atteso k=4")
        else:
            print("OK: k=4 rispettato")

        prev_score = None
        for idx, hit in enumerate(results, start=1):
            print(f"\n--- Result {idx} ---")

            if not isinstance(hit, dict):
                overall_ok = False
                print(f"FAIL: il risultato non e' un dict ma {type(hit).__name__}")
                continue

            missing = [f for f in REQUIRED_FIELDS if f not in hit]
            if missing:
                overall_ok = False
                print(f"FAIL: campi mancanti: {missing}")
            else:
                print("OK: campi presenti")

            score = hit.get("score")
            if score is None:
                overall_ok = False
                print("FAIL: score assente")
            else:
                print(f"score: {score}")
                if prev_score is not None and isinstance(score, (int, float)) and isinstance(prev_score, (int, float)):
                    if score > prev_score:
                        print("ATTENZIONE: score non ordinato in modo decrescente")
                prev_score = score

            print(f"chunk_id: {hit.get('chunk_id')}")
            print(f"title: {hit.get('title')}")
            print(f"text: {short(hit.get('text'))}")

    print("\n" + "=" * 80)
    if overall_ok:
        print("ESITO FINALE: OK - retrieval utilizzabile per chiusura Sprint 2")
        return 0

    print("ESITO FINALE: KO/PARZIALE - correggere i punti segnalati prima di chiudere Sprint 2")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
