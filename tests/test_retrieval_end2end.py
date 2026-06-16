from pathlib import Path
import sys
import traceback
import inspect

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

QUERIES = [
    "terms and definitions",
    "security functional requirements",
    "attack potential",
]

REQUIRED_KEYS = ["chunk_id", "title", "text", "score"]


def short_text(value, limit=220):
    text = "" if value is None else str(value)
    text = text.replace("\n", " ").strip()
    return text[:limit] + ("..." if len(text) > limit else "")


def print_result_item(i, item):
    print(f"\n--- Risultato {i} ---")

    if isinstance(item, dict):
        missing = [k for k in REQUIRED_KEYS if k not in item]
        if missing:
            print(f"Campi mancanti: {missing}")
        else:
            print("Campi minimi presenti: OK")

        print("chunk_id:", item.get("chunk_id"))
        print("title   :", item.get("title"))
        print("score   :", item.get("score"))
        print("text    :", short_text(item.get("text")))
        return isinstance(item.get("text"), str) and len(item.get("text", "").strip()) > 0

    print(f"Tipo inatteso: {type(item).__name__}")
    print(item)
    return False


def call_retriever(fn, query):
    sig = inspect.signature(fn)
    params = sig.parameters

    if "k" in params:
        return fn(query, k=4)

    return fn(query)


def main():
    print("=" * 80)
    print("TEST RETRIEVAL END-TO-END")
    print("=" * 80)

    try:
        from app.services.retriever import retrieve_chunks
        print("Import app.services.retriever.retrieve_chunks: OK")
    except Exception as e:
        print("ERRORE IMPORT")
        print(e)
        traceback.print_exc()
        return 1

    overall_ok = True

    for query in QUERIES:
        print("\n" + "=" * 80)
        print(f"QUERY: {query}")
        print("=" * 80)

        try:
            results = call_retriever(retrieve_chunks, query)
        except Exception as e:
            overall_ok = False
            print("ERRORE ESECUZIONE RETRIEVER")
            print(e)
            traceback.print_exc()
            continue

        if not isinstance(results, list):
            overall_ok = False
            print(f"FAIL: output non lista ma {type(results).__name__}")
            continue

        print(f"Numero risultati: {len(results)}")

        if len(results) == 0:
            overall_ok = False
            print("FAIL: nessun risultato restituito")
            continue

        if len(results) != 4:
            overall_ok = False
            print("ATTENZIONE: numero risultati diverso da 4")
        else:
            print("OK: k=4 rispettato")

        valid_items = 0
        for i, item in enumerate(results, start=1):
            if print_result_item(i, item):
                valid_items += 1

        if valid_items == 0:
            overall_ok = False
            print("FAIL: nessun risultato con testo utile")

    print("\n" + "=" * 80)
    if overall_ok:
        print("ESITO FINALE: OK - retrieval end-to-end funzionante")
        return 0

    print("ESITO FINALE: PARZIALE/KO - retrieval da correggere")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
