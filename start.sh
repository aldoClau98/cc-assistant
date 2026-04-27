#!/usr/bin/env bash
set -euo pipefail

# ============================================================
# start
# ============================================================
# Version list / problemi risolti
# v2.0
# - Aggiunta attesa attiva per Qdrant dopo docker start.
# - Sostituito check immediato con check di readiness su /readyz.
# - Aggiunta attesa attiva anche per Ollama prima di procedere.
# - Aggiunto controllo sulla porta FastAPI per evitare doppio avvio.
# - Aggiunti messaggi diagnostici più utili in caso di fallimento.
# - Reso lo script più robusto con 'set -euo pipefail'.
#
# v3.0
# - Aggiunto fallback da lsof a ss per il controllo porte.
# - Aggiunto check docker inspect su Qdrant per distinguere running/crash.
# - Aggiunto dump automatico dei log Qdrant in caso di timeout.
# - Aggiunto dump stato Ollama in caso di timeout.
# - Aggiunto avviso se Docker risulta installato via snap.
#
# v4.0
# - Rimossi i path assoluti e resa portabile la root del progetto.
# - Aggiunto caricamento opzionale di .env.
# - Uniformati i messaggi di log.
# - Ripulita la struttura del codice e aggiunti commenti essenziali.
# ============================================================

# Risolve la root del progetto dalla posizione dello script.
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR" && pwd)"
VENV_PATH="$PROJECT_ROOT/.venv"

# Config runtime di default.
QDRANT_CONTAINER="qdrant"
FASTAPI_APP="app.api.main:app"
FASTAPI_HOST="127.0.0.1"
FASTAPI_PORT="8000"
QDRANT_HOST="127.0.0.1"
QDRANT_PORT="6333"
OLLAMA_HOST="127.0.0.1"
OLLAMA_PORT="11434"

# Endpoint di health / readiness.
QDRANT_READY_URL=""
OLLAMA_TAGS_URL=""

log() { printf '[start] %s\n' "$1"; }
warn() { printf '[start][warning] %s\n' "$1"; }
error() { printf '[start][error] %s\n' "$1" >&2; }

# Verifica che un comando esista nel PATH.
require_cmd() {
  command -v "$1" >/dev/null 2>&1 || {
    error "Missing command: $1"
    exit 1
  }
}

# Check HTTP semplice.
check_http() {
  curl -fsS "$1" >/dev/null 2>&1
}

# Attesa attiva per endpoint HTTP.
wait_for_http() {
  local url="$1"
  local max_attempts="$2"
  local delay_seconds="$3"
  local label="$4"
  local attempt=1

  while [[ "$attempt" -le "$max_attempts" ]]; do
    if check_http "$url"; then
      return 0
    fi
    log "Waiting for $label... attempt $attempt/$max_attempts"
    sleep "$delay_seconds"
    attempt=$((attempt + 1))
  done

  return 1
}

# Controlla se una porta è in uso.
# Prima prova con lsof, poi usa ss come fallback.
port_in_use() {
  local port="$1"

  if command -v lsof >/dev/null 2>&1; then
    lsof -ti tcp:"$port" >/dev/null 2>&1
    return $?
  fi

  if command -v ss >/dev/null 2>&1; then
    ss -ltn | awk '{print $4}' | grep -Eq "(^|:)$port$"
    return $?
  fi

  return 1
}

# Verifica se il container esiste.
container_exists() {
  local name="$1"
  docker ps -a --format '{{.Names}}' | grep -qx "$name"
}

# Verifica se il container è davvero running.
container_is_running() {
  local name="$1"
  [[ "$(docker inspect -f '{{.State.Running}}' "$name" 2>/dev/null || echo false)" == "true" ]]
}

# Avvisa se Docker arriva da snap.
warn_if_docker_snap() {
  if command -v snap >/dev/null 2>&1; then
    if snap list 2>/dev/null | grep -q '^docker '; then
      warn "Docker appears to be installed via snap"
      warn "snap + AppArmor can cause container runtime issues on Ubuntu"
    fi
  fi
}

# Carica .env se presente e applica fallback sicuri.
load_env_file() {
  local env_file="$PROJECT_ROOT/.env"

  if [[ -f "$env_file" ]]; then
    # Carica solo variabili semplici KEY=VALUE.
    set -a
    # shellcheck disable=SC1090
    source "$env_file"
    set +a
    log ".env loaded"
  else
    warn ".env not found; using internal defaults"
  fi

  FASTAPI_HOST="${FASTAPI_HOST:-127.0.0.1}"
  FASTAPI_PORT="${FASTAPI_PORT:-8000}"
  QDRANT_CONTAINER="${QDRANT_CONTAINER:-qdrant}"
  QDRANT_HOST="${QDRANT_HOST:-127.0.0.1}"
  QDRANT_PORT="${QDRANT_PORT:-6333}"
  OLLAMA_HOST="${OLLAMA_HOST:-127.0.0.1}"
  OLLAMA_PORT="${OLLAMA_PORT:-11434}"

  QDRANT_READY_URL="http://${QDRANT_HOST}:${QDRANT_PORT}/readyz"
  OLLAMA_TAGS_URL="http://${OLLAMA_HOST}:${OLLAMA_PORT}/api/tags"
}

main() {
  log "CC Assistant startup"
  log "Project root: $PROJECT_ROOT"
  echo

  require_cmd docker
  require_cmd curl
  require_cmd python3

  warn_if_docker_snap
  load_env_file

  [[ -d "$PROJECT_ROOT" ]] || {
    error "Project root not found: $PROJECT_ROOT"
    exit 1
  }

  cd "$PROJECT_ROOT"

  # Il virtualenv deve essere già stato creato da setup.sh.
  [[ -d "$VENV_PATH" ]] || {
    error "Virtual environment not found: $VENV_PATH"
    error "Run ./setup.sh first"
    exit 1
  }

  # Non avvio Docker qui: start deve solo fallire con messaggio chiaro se il daemon non risponde.
  if ! docker info >/dev/null 2>&1; then
    error "Docker daemon is not reachable"
    error "Check with: systemctl status docker --no-pager"
    exit 1
  fi

  # Se Qdrant esiste ma non gira, provo a farlo partire.
  if docker ps --format '{{.Names}}' | grep -qx "$QDRANT_CONTAINER"; then
    log "Qdrant already running"
  elif container_exists "$QDRANT_CONTAINER"; then
    docker start "$QDRANT_CONTAINER" >/dev/null
    log "Qdrant container started"
  else
    error "Qdrant container '$QDRANT_CONTAINER' not found"
    error "Create it first before running start"
    exit 1
  fi

  # Se il container è partito ma crasha subito, mostro i log.
  if ! container_is_running "$QDRANT_CONTAINER"; then
    error "Qdrant container is not in running state"
    echo "Last Qdrant logs:"
    docker logs "$QDRANT_CONTAINER" --tail 50 || true
    exit 1
  fi

  # Aspetto la readiness HTTP reale del servizio.
  if ! wait_for_http "$QDRANT_READY_URL" 15 2 "Qdrant"; then
    error "Qdrant is not ready on $QDRANT_READY_URL"
    echo "Last Qdrant logs:"
    docker logs "$QDRANT_CONTAINER" --tail 50 || true
    exit 1
  fi

  log "Qdrant OK"

  # Avvio Ollama come servizio locale solo se non è già attivo.
  if ! systemctl is-active --quiet ollama; then
    log "Starting Ollama service"
    sudo systemctl start ollama
  else
    log "Ollama service already active"
  fi

  # Aspetto che l'API locale di Ollama risponda.
  if ! wait_for_http "$OLLAMA_TAGS_URL" 15 2 "Ollama"; then
    error "Ollama is not responding on $OLLAMA_TAGS_URL"
    echo "Ollama status:"
    systemctl status ollama --no-pager || true
    echo "Last Ollama logs:"
    journalctl -u ollama -n 30 --no-pager || true
    exit 1
  fi

  log "Ollama OK"

  # Attivo il virtualenv locale del repo.
  # shellcheck disable=SC1091
  source "$VENV_PATH/bin/activate"
  require_cmd uvicorn

  # Evita doppio avvio FastAPI sulla stessa porta.
  if port_in_use "$FASTAPI_PORT"; then
    error "Port $FASTAPI_PORT is already in use"
    if command -v lsof >/dev/null 2>&1; then
      echo "Port details (lsof):"
      lsof -i :"$FASTAPI_PORT" || true
    elif command -v ss >/dev/null 2>&1; then
      echo "Port details (ss):"
      ss -ltnp | grep -E "(^|:)$FASTAPI_PORT\\b" || true
    fi
    exit 1
  fi

  echo
  log "Starting FastAPI"
  log "App : http://$FASTAPI_HOST:$FASTAPI_PORT"
  log "Docs: http://$FASTAPI_HOST:$FASTAPI_PORT/docs"
  echo

  exec uvicorn "$FASTAPI_APP" --reload --host "$FASTAPI_HOST" --port "$FASTAPI_PORT"
}

main "$@"
