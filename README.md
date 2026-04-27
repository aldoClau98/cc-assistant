# CC Assistant

Local project bootstrap for a FastAPI backend with Ollama, Qdrant and SQLite.

## Prerequisiti

- Ubuntu 24.04
- Python 3
- Docker
- Ollama
- Git

## Quick start

```bash
git clone https://github.com/aldoClau98/cc-assistant.git
cd cc-assistant
cp .env.example .env
chmod +x setup.sh start.sh stop.sh status.sh
./setup.sh
./status.sh
./start.sh
```

## Verifiche rapide

Backend:
```bash
curl -fsS http://127.0.0.1:8000/ || echo "backend KO"
```

Docs FastAPI:
```bash
xdg-open http://127.0.0.1:8000/docs
```

Qdrant:
```bash
curl -fsS http://127.0.0.1:6333/readyz || echo "qdrant KO"
```

Ollama:
```bash
curl -fsS http://127.0.0.1:11434/api/tags || echo "ollama KO"
```

## Script

- `./setup.sh` prepara ambiente e dipendenze
- `./status.sh` controlla stato e configurazione
- `./start.sh` avvia il progetto
- `./stop.sh` ferma il progetto
