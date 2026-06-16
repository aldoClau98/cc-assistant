
"""
Qdrant esiste?”


Contesto breve
--------------
Questo script serve a verificare se Qdrant e' raggiungibile dal progetto
e se la collection usata dal retriever contiene gia' dati.

Funziona sia se lo lanci dalla root del progetto, sia se lo salvi/esegui
dentro la cartella tests/.

Controlli:
1. trova automaticamente la root del progetto
2. prova piu' import possibili del modulo qdrantclient
3. crea il client Qdrant
4. legge la collection di default
5. conta i punti salvati
"""

from pathlib import Path
import sys
import traceback
import os

from qdrant_client import QdrantClient


def find_project_root(start: Path) -> Path:
    current = start.resolve()
    if current.is_file():
        current = current.parent

    for candidate in [current, *current.parents]:
        if (candidate / "source").exists() or (candidate / "app").exists():
            return candidate

    raise RuntimeError("Impossibile trovare la root del progetto.")


def guess_collection_name():
    candidates = [
        os.getenv("QDRANT_COLLECTION"),
        os.getenv("QDRANT_COLLECTION_NAME"),
        os.getenv("COLLECTION_NAME"),
        "cc_chunks",
        "cc_assistant",
        "documents",
    ]
    for name in candidates:
        if name:
            return name
    return "cc_chunks"


def build_client():
    host = os.getenv("QDRANT_HOST", "localhost")
    port = int(os.getenv("QDRANT_PORT", "6333"))
    url = os.getenv("QDRANT_URL")

    if url:
        return QdrantClient(url=url)

    return QdrantClient(host=host, port=port)


def main():
    try:
        project_root = find_project_root(Path(__file__))
        if str(project_root) not in sys.path:
            sys.path.insert(0, str(project_root))

        print("=" * 80)
        print("VERIFICA QDRANT - Sprint 2")
        print("=" * 80)
        print(f"Project root rilevata: {project_root}")
        print("Obiettivo: verificare se Qdrant e' raggiungibile e se contiene dati.\n")
    except Exception as e:
        print("ERRORE ROOT")
        print(e)
        traceback.print_exc()
        return 1

    try:
        client = build_client()
        print("Import qdrant_client: OK")
        print("Connessione client creata: OK")
    except Exception as e:
        print("ERRORE CLIENT")
        print(e)
        traceback.print_exc()
        return 2

    collection_name = guess_collection_name()
    print(f"Collection tentata: {collection_name}")

    try:
        collections = client.get_collections()
        names = [c.name for c in collections.collections]
        print(f"Collection disponibili: {names}")
    except Exception as e:
        print("ERRORE LETTURA COLLECTIONS")
        print(e)
        traceback.print_exc()
        return 3

    if collection_name not in names:
        print("ATTENZIONE: la collection attesa non e' presente.")
        if names:
            collection_name = names[0]
            print(f"Uso la prima collection trovata per il test: {collection_name}")
        else:
            print("ESITO: KO - Qdrant raggiungibile ma nessuna collection presente.")
            return 4

    try:
        info = client.get_collection(collection_name=collection_name)
        print("\nCollection trovata: OK")
        print(info)
    except Exception as e:
        print("ERRORE GET COLLECTION")
        print(e)
        traceback.print_exc()
        return 5

    try:
        count_result = client.count(collection_name=collection_name, exact=True)
        count_value = getattr(count_result, "count", count_result)
        print(f"\nNumero punti presenti nella collection: {count_value}")

        if isinstance(count_value, int) and count_value > 0:
            print("\nESITO: OK")
            print("Qdrant funziona e la collection contiene dati.")
            return 0
        else:
            print("\nESITO: PARZIALE")
            print("Qdrant risponde, ma la collection e' vuota.")
            return 6

    except Exception as e:
        print("ERRORE COUNT")
        print(e)
        traceback.print_exc()
        return 7


if __name__ == "__main__":
    raise SystemExit(main())
