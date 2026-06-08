from app.ingestion.load_documents import main as load_documents_main
from app.ingestion.normalize_text import main as normalize_text_main


def main() -> None:
    print("Step 1/2 - Loading documents...")
    load_documents_main()

    print("Step 2/2 - Normalizing documents...")
    normalize_text_main()

    print("Ingestion base completed.")


if __name__ == "__main__":
    main()
