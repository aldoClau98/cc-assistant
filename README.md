# Guida setup CC Assistant

Setup orientato a Ubuntu. Passi brevi. Nessuna automazione nascosta.

## Ambito

Questo bootstrap prepara solo il repository. Le dipendenze di sistema vanno installate prima: Python, Docker Engine, Ollama, curl e Git.[1][2][3]

Per questo progetto usare Docker Engine dal repository `apt` ufficiale di Docker. Non usare Docker da Snap, perché può creare problemi con AppArmor e bind mount.[2][4]

## Prerequisiti

Richiesti su Ubuntu:

- Git.[1]
- curl.[2]
- Python 3 con supporto `venv` e `pip`.[1][5]
- Docker Engine dal repository ufficiale Docker.[2]
- Ollama per servire i modelli in locale.[3]

## Aggiornare il sistema

Aggiornare prima i metadati dei pacchetti.

```bash
sudo apt update
```

Se `apt update` fallisce per un repository `cdrom:`, rimuovere o commentare la voce del supporto di installazione dai sorgenti APT e rilanciare il comando.[6][7]

## Installare i pacchetti base

Installare Git, curl e gli strumenti runtime di Python.

```bash
sudo apt install -y git curl python3 python3-venv python3-pip
```

La documentazione Ubuntu indica `python3-full` come setup Python più completo, ma `python3`, `python3-venv` e `python3-pip` bastano per questo progetto.[1][8]

## Installare Docker Engine

Configurare il repository ufficiale Docker.[2]

```bash
sudo apt install -y ca-certificates curl
sudo install -m 0755 -d /etc/apt/keyrings
sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
sudo chmod a+r /etc/apt/keyrings/docker.asc
```

Aggiungere il repository.[2]

```bash
sudo tee /etc/apt/sources.list.d/docker.sources <<EOF2
Types: deb
URIs: https://download.docker.com/linux/ubuntu
Suites: $(. /etc/os-release && echo "${UBUNTU_CODENAME:-$VERSION_CODENAME}")
Components: stable
Architectures: $(dpkg --print-architecture)
Signed-By: /etc/apt/keyrings/docker.asc
EOF2
sudo apt update
```

Installare Docker Engine e i plugin.[2]

```bash
sudo apt install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
```

Opzionale ma consigliato: usare Docker senza `sudo`.[2]

```bash
sudo usermod -aG docker $USER
newgrp docker
```

Verificare Docker.[2]

```bash
docker --version
docker info
docker run hello-world
```

## Installare Ollama

Installare Ollama su Linux.[3]

```bash
curl -fsSL https://ollama.com/download/ollama-linux-amd64.tar.zst | sudo tar x -C /usr
```

Verificare il binario.

```bash
ollama --version
```

Avviare il servizio se serve, poi scaricare un modello.[3]

```bash
sudo systemctl enable --now ollama || true
ollama pull llama3.2
ollama list
```

## Clonare il repository

```bash
git clone <URL_DEL_REPOSITORY>
cd cc-assistant
```

## Preparare il progetto

Eseguire il bootstrap del progetto. Questo crea `.venv`, installa le dipendenze Python da `requirements.txt`, prepara `.env`, SQLite e lo storage locale.[5][9]

```bash
chmod +x setup.sh start.sh stop.sh status.sh
./setup.sh
```

## Avviare i servizi

Avviare lo stack locale.

```bash
./start.sh
```

Runtime atteso:

- FastAPI su `127.0.0.1:8000`.[10]
- Qdrant su `127.0.0.1:6333`.[10]
- API Ollama su `127.0.0.1:11434`.[10]

## Controllare lo stato

Usare lo script di verifica.

```bash
./status.sh
```

Lo script controlla file di progetto, virtualenv, Docker, Qdrant, Ollama ed endpoint FastAPI.[10]

## Fermare i servizi

Arrestare lo stack locale.

```bash
./stop.sh
```

`stop.sh` ferma FastAPI, il container Qdrant e Ollama se attivo.[11]

## Validazione rapida

Flusso minimo di verifica:

```bash
./setup.sh
./start.sh
./status.sh
curl -fsS http://127.0.0.1:8000/
curl -fsS http://127.0.0.1:6333/readyz
curl -fsS http://127.0.0.1:11434/api/tags
./stop.sh
```

## Note

`setup.sh` non gestisce la riparazione di Ubuntu o dei pacchetti di sistema. Se Python, Docker, Ollama o APT sono rotti a livello host, correggere prima la macchina e poi rilanciare il bootstrap del progetto.[6][1][9]

Tenere separate dipendenze di sistema e dipendenze di progetto. Ubuntu installa il runtime; `.venv` e `pip` installano solo i pacchetti Python del progetto.[5][12]
EOF && ls -l output/README-IT.md
