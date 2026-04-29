#!/usr/bin/env bash
set -euo pipefail

# ============================================================
# start.sh
# ============================================================
# Changelog sintetico
# v2.0
# - Aggiunta attesa attiva per Qdrant dopo docker start.
# - Sostituito check immediato con check di readiness su /readyz.
# - Aggiunta attesa attiva anche per Ollama prima di procedere.
# - Aggiunto controllo sulla porta FastAPI per evitare doppio avvio.
# - Aggiunti messaggi diagnostici più utili in caso di fallimento.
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
#
# v5.0
# - Se il container Qdrant non esiste, viene creato automaticamente.
# - Se esiste ma è fermo, viene avviato.
# - Se è già attivo, lo script continua.
# - Rafforzata la gestione del primo avvio su macchina nuova.
# ============================================================

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR" && pwd)"
VENV_PATH="$PROJECT_ROOT/.venv"
ENV_FILE="$PROJECT_ROOT/.env"
QDRANT_STORAGE_DIR="$PROJECT_ROOT/qdrant_storage"

FASTAPI_APP="app.api.main:app"
FASTAPI_HOST="127.0.0.1"
FASTAPI_PORT="8000"
QDRANT_CONTAINER="qdrant"
QDRANT_HOST="127.0.0.1"
QDRANT_PORT="6333"
QDRANT_GRPC_PORT="6334"
OLLAMA_HOST="127.0.0.1"
OLLAMA_PORT="11434"

QDRANT_READY_URL=""
OLLAMA_TAGS_URL=""

log() { printf '[start] %s\n' "$1"; }
warn() { printf '[start][warning] %s\n' "$1"; }
error() { printf '[start][error] %s\n' "$1" >&2; }

require_cmd() {
  command -v "$1" >/dev/null 2>&1 || {
    error "Missing command: $1"
    exit 1
  }
}

check_http() {
  curl -fsS "$1" >/dev/null 2>&1
}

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

container_exists() {
  local name="$1"
  docker ps -a --format '{{.Names}}' | grep -qx "$name"
}

container_is_running() {
  local name="$1"
  [[ "$(docker inspect -f '{{.State.Running}}' "$name" 2>/dev/null || echo false)" == "true" ]]
}

warn_if_docker_snap() {
  if command -v snap >/dev/null 2>&1; then
    if snap list 2>/dev/null | grep -q '^docker '; then
      warn "Docker appears to be installed via snap"
      warn "snap + AppArmor can cause container runtime issues on Ubuntu"
    fi
  fi
}

load_env_file() {
  if [[ -f "$ENV_FILE" ]]; then
    set -a
    # shellcheck disable=SC1090
    source "$ENV_FILE"
    set +a
    log ".env loaded"
  else
    warn ".env not found; using internal defaults"
  fi

  FASTAPI_APP="${FASTAPI_APP:-app.api.main:app}"
  FASTAPI_HOST="${FASTAPI_HOST:-127.0.0.1}"
  FASTAPI_PORT="${FASTAPI_PORT:-8000}"
  QDRANT_CONTAINER="${QDRANT_CONTAINER:-qdrant}"
  QDRANT_HOST="${QDRANT_HOST:-127.0.0.1}"
  QDRANT_PORT="${QDRANT_PORT:-6333}"
  QDRANT_GRPC_PORT="${QDRANT_GRPC_PORT:-6334}"
  OLLAMA_HOST="${OLLAMA_HOST:-127.0.0.1}"
  OLLAMA_PORT="${OLLAMA_PORT:-11434}"

  QDRANT_READY_URL="http://${QDRANT_HOST}:${QDRANT_PORT}/readyz"
  OLLAMA_TAGS_URL="http://${OLLAMA_HOST}:${OLLAMA_PORT}/api/tags"
}

ensure_runtime_prerequisites() {
  require_cmd docker
  require_cmd curl
  require_cmd python3

  [[ -d "$PROJECT_ROOT" ]] || {
    error "Project root not found: $PROJECT_ROOT"
    exit 1
  }

  [[ -d "$VENV_PATH" ]] || {
    error "Virtual environment not found: $VENV_PATH"
    error "Run ./setup.sh first"
    exit 1
  }

  [[ -x "$VENV_PATH/bin/python" ]] || {
    error "Python not found in virtual environment"
    error "Run ./setup.sh again"
    exit 1
  }

  if ! "$VENV_PATH/bin/python" -m pip --version >/dev/null 2>&1; then
    error "pip is not working inside .venv"
    error "Run ./setup.sh again"
    exit 1
  fi

  if ! docker info >/dev/null 2>&1; then
    error "Docker daemon is not reachable"
    error "Check with: systemctl status docker --no-pager"
    exit 1
  fi

  mkdir -p "$QDRANT_STORAGE_DIR"
}

ensure_qdrant() {
  # Business logic:
  # - Primo avvio: il container può non esistere ancora.
  # - Avvii successivi: può esistere ma essere fermo.
  # - Se è già attivo, non facciamo nulla.
  if docker ps --format '{{.Names}}' | grep -qx "$QDRANT_CONTAINER"; then
    log "Qdrant already running"
  elif container_exists "$QDRANT_CONTAINER"; then
    docker start "$QDRANT_CONTAINER" >/dev/null
    log "Qdrant container started"
  else
    log "Qdrant container '$QDRANT_CONTAINER' not found; creating it"
    docker run -d \
      --name "$QDRANT_CONTAINER" \
      -p "$QDRANT_PORT:6333" \
      -p "$QDRANT_GRPC_PORT:6334" \
      -v "$QDRANT_STORAGE_DIR:/qdrant/storage" \
      qdrant/qdrant >/dev/null
    log "Qdrant container created"
  fi

  if ! container_is_running "$QDRANT_CONTAINER"; then
    error "Qdrant container is not in running state"
    echo "Last Qdrant logs:"
    docker logs "$QDRANT_CONTAINER" --tail 50 || true
    exit 1
  fi

  if ! wait_for_http "$QDRANT_READY_URL" 20 2 "Qdrant"; then
    error "Qdrant is not ready on $QDRANT_READY_URL"
    echo "Last Qdrant logs:"
    docker logs "$QDRANT_CONTAINER" --tail 50 || true
    exit 1
  fi

  log "Qdrant OK"
}

ensure_ollama() {
  # Business logic:
  # - Se Ollama risponde già, continuiamo.
  # - Altrimenti proviamo a far partire il servizio.
  if check_http "$OLLAMA_TAGS_URL"; then
    log "Ollama service already active"
  else
    log "Starting Ollama service"

    if command -v systemctl >/dev/null 2>&1; then
      if systemctl --user start ollama >/dev/null 2>&1; then
        :
      elif sudo -n systemctl start ollama >/dev/null 2>&1; then
        :
      else
        warn "Could not start Ollama automatically via systemctl"
      fi
    else
      warn "systemctl not available; start Ollama manually if needed"
    fi
  fi

  if ! wait_for_http "$OLLAMA_TAGS_URL" 15 2 "Ollama"; then
    error "Ollama is not responding on $OLLAMA_TAGS_URL"
    echo "Ollama status:"
    systemctl status ollama --no-pager 2>/dev/null || true
    echo "Last Ollama logs:"
    journalctl -u ollama -n 30 --no-pager 2>/dev/null || true
    exit 1
  fi

  log "Ollama OK"
}

start_fastapi() {
  # Attivo il virtualenv locale del repo.
  # shellcheck disable=SC1091
  source "$VENV_PATH/bin/activate"

  require_cmd uvicorn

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

main() {
  log "CC Assistant startup"
  log "Project root: $PROJECT_ROOT"
  echo

  warn_if_docker_snap
  load_env_file
  ensure_runtime_prerequisites

  cd "$PROJECT_ROOT"

  ensure_qdrant
  ensure_ollama
  start_fastapi
}

main "$@"
