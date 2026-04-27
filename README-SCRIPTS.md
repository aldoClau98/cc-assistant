# Script di avvio e controllo - CC Assistant

Questi script servono per gestire l'ambiente di sviluppo locale del progetto in `/home/aldo/workspace/cc-assistant`.[cite:61][cite:8][cite:85]

## File inclusi

- `start-dev.sh`: avvia Docker se serve, avvia Qdrant, avvia Ollama e lancia FastAPI in foreground.[cite:61][cite:8][cite:85]
- `stop-dev.sh`: ferma backend FastAPI, Qdrant e Ollama.[cite:61][cite:8]
- `status-dev.sh`: mostra lo stato rapido dei tre componenti principali e dei relativi endpoint locali.[cite:61][cite:8]

## Copia nel progetto

Copia questi file dentro la tua cartella progetto reale:[cite:61]

```bash
cp output/cc-assistant-scripts/start-dev.sh /home/aldo/workspace/cc-assistant/
cp output/cc-assistant-scripts/stop-dev.sh /home/aldo/workspace/cc-assistant/
cp output/cc-assistant-scripts/status-dev.sh /home/aldo/workspace/cc-assistant/
cp output/cc-assistant-scripts/README-SCRIPTS.md /home/aldo/workspace/cc-assistant/
```

## Permessi iniziali

Rendi eseguibili gli script una sola volta.[cite:61]

```bash
cd /home/aldo/workspace/cc-assistant
chmod +x start-dev.sh stop-dev.sh status-dev.sh
```

## Uso quotidiano

### 1. Controllo veloce stato

Prima di iniziare, puoi vedere la situazione generale con:[cite:61][cite:8]

```bash
cd /home/aldo/workspace/cc-assistant
./status-dev.sh
```

### 2. Avvio ambiente

Per tirare su tutto il progetto, usa:[cite:61][cite:8][cite:85]

```bash
cd /home/aldo/workspace/cc-assistant
./start-dev.sh
```

Questo script fa queste operazioni, in ordine:[cite:61][cite:8][cite:85]

- controlla che i comandi base esistano;
- entra nella cartella progetto;
- verifica Docker e prova ad avviarlo se non risponde;
- avvia il container `qdrant` se esiste ma è fermo;
- controlla che Qdrant risponda su `http://127.0.0.1:6333`;
- avvia Ollama come servizio `systemd`;
- controlla che Ollama risponda su `http://127.0.0.1:11434/api/tags`;
- attiva il virtualenv `.venv`;
- lancia `uvicorn app.api.main:app --reload --host 127.0.0.1 --port 8000`.[cite:61][cite:8][cite:85]

### 3. Stop ambiente

Quando hai finito di lavorare, usa:[cite:61][cite:8]

```bash
cd /home/aldo/workspace/cc-assistant
./stop-dev.sh
```

Lo script prova a fare questo:[cite:61][cite:8]

- chiude i processi in ascolto sulla porta `8000`;
- ferma il container `qdrant`;
- ferma il servizio `ollama`.

## Endpoint utili

- FastAPI app: `http://127.0.0.1:8000`.[cite:85]
- FastAPI docs: `http://127.0.0.1:8000/docs`.[cite:85]
- Qdrant API: `http://127.0.0.1:6333`.
- Ollama API: `http://127.0.0.1:11434/api/tags`.[cite:8]

## Verifiche manuali

Se vuoi testare i servizi senza usare gli script, puoi usare questi comandi.[cite:61][cite:8]

### Qdrant

```bash
docker ps -a | grep qdrant
docker logs qdrant --tail 50
curl http://127.0.0.1:6333
```

`docker start` è il comando corretto per riavviare un container già creato.[cite:61]

### Ollama

```bash
systemctl status ollama --no-pager
journalctl -e -u ollama
curl http://127.0.0.1:11434/api/tags
```

La documentazione Linux di Ollama indica l'uso di `systemctl` per il servizio e `journalctl` per i log.[cite:8]

### FastAPI

```bash
cd /home/aldo/workspace/cc-assistant
source .venv/bin/activate
uvicorn app.api.main:app --reload --host 127.0.0.1 --port 8000
```

L'uso di Uvicorn con `--reload` è il flusso tipico di sviluppo locale.[cite:85]

## Note pratiche

- `start-dev.sh` lancia Uvicorn in foreground, quindi il terminale resta occupato finché non premi `CTRL+C`.[cite:85]
- `CTRL+C` ferma il backend, ma non spegne automaticamente Qdrant e Ollama; per quello usa `./stop-dev.sh`.
- Se `start-dev.sh` chiede la password, è normale: `systemctl` può richiedere privilegi sudo per gestire Docker e Ollama su Ubuntu.[cite:8]
- Se il container `qdrant` non esiste più, `start-dev.sh` si ferma e ti chiede di ricrearlo prima con `docker run`.[cite:61]
