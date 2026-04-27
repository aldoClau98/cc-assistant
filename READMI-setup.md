# Setup bootstrap per CC Assistant

## Scopo

`setup.sh` prepara l’ambiente locale senza avviare i servizi. Il bootstrap resta separato dalla logica di runtime di `start-dev.sh` e `stop-dev.sh`.

## Principio di progetto

Lo script deve essere eseguito dentro la cartella del repository, ma funziona in modo indipendente dal path assoluto perché risolve la root a partire dalla posizione del file.

## Cosa fa

- Verifica la presenza di `requirements.txt`.
- Crea `.venv` se non esiste.
- Installa le dipendenze Python.
- Crea `db/app.sqlite` se manca.
- Crea `qdrant_storage/` se manca.
- Crea `.env` solo se non esiste.
- Controlla Docker e membership nel gruppo `docker`.
- Controlla Ollama e avvisa se non ci sono modelli caricati.
- Verifica la raggiungibilità di Qdrant, senza avviarlo.

## Comportamento sicuro

Lo script non sovrascrive configurazioni già presenti. In particolare:

- Se `.env` esiste, non viene toccato.
- Se `.venv` esiste, non viene ricreato.
- Se `qdrant_storage/` esiste, non viene cancellata.
- Se `db/app.sqlite` esiste, non viene sovrascritto.

## File `.env`

Se il file manca, `setup.sh` crea un `.env` minimale con soli valori locali e sicuri:

- host e porte di FastAPI;
- host e porta di Qdrant;
- host e porta di Ollama;
- nome container Qdrant.

Il file serve come base locale, non come configurazione rigida da versionare con segreti.

## Ollama

Il setup controlla solo se Ollama è disponibile e se l’API locale risponde su `/api/tags`. Se il servizio risponde ma non ci sono modelli, lo script mostra un warning tecnico chiaro.

## Qdrant

Il setup non avvia Qdrant. Si limita a creare la cartella di storage locale e a verificare se il servizio è già raggiungibile. L’avvio reale resta responsabilità di `start-dev.sh`.

## Uso

```bash
cd <repo>
chmod +x setup.sh
./setup.sh
```

## Sequenza consigliata

1. Clonare il repository.
2. Entrare nella cartella del progetto.
3. Eseguire `./setup.sh`.
4. Eseguire `./status-dev.sh`.
5. Eseguire `./start-dev.sh`.

## Verifiche finali

- `python3 --version`
- `docker info`
- `curl http://127.0.0.1:11434/api/tags`
- `curl http://127.0.0.1:6333/readyz`
- presenza di `.venv`, `.env`, `db/app.sqlite`, `qdrant_storage/`
