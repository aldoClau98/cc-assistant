#!/usr/bin/env bash
set -euo pipefail

# ============================================================
# stop.sh
# ============================================================
# Changelog sintetico
# v1.0
# - Stop base di FastAPI, Qdrant e Ollama.
#
# v2.0
# - Aggiunto fallback da stop soft a kill -9 per FastAPI.
# - Aggiunto controllo su stato reale di Ollama.
#
# v3.0
# - Aggiunto fallback sudo per docker stop in caso di permessi.
# - Migliorati i messaggi di stato per Qdrant e Ollama.
#
# v4.0
# - Rimossi i path assoluti e resa portabile la root del progetto.
# - Aggiunto caricamento opzionale di .env.
# - Uniformati i log allo stile di start.
# - Ripulita la struttura del codice e aggiunti commenti essenziali.
#
# v5.0
# - Aggiunto stop FastAPI via PID file come strategia primaria.
# - Lasciato fallback su porta solo se il PID file manca o è sporco.
# - Migliorata la gestione di Ollama con systemctl --user e sudo -n.
# - Distinti i casi: servizio/container assente, fermo o attivo.
# ============================================================

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR" && pwd)"
ENV_FILE="$PROJECT_ROOT/.env"
UVICORN_PID_FILE="$PROJECT_ROOT/.uvicorn.pid"

QDRANT_CONTAINER="qdrant"
FASTAPI_PORT="8000"

log() { printf '[stop] %s\n' "$1"; }
warn() { printf '[stop][warning] %s\n' "$1"; }
error() { printf '[stop][error] %s\n' "$1" >&2; }

# Verifica se un comando esiste.
have_cmd() {
  command -v "$1" >/dev/null 2>&1
}

# Carica .env e applica fallback.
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

  FASTAPI_PORT="${FASTAPI_PORT:-8000}"
  QDRANT_CONTAINER="${QDRANT_CONTAINER:-qdrant}"
}

# Ritorna i PID in ascolto sulla porta.
get_port_pids() {
  local port="$1"

  if have_cmd lsof; then
    lsof -ti tcp:"$port" 2>/dev/null || true
    return 0
  fi

  if have_cmd ss; then
    ss -ltnp 2>/dev/null | sed -n 's/.*pid=\([0-9]\+\).*/\1/p' | sort -u || true
    return 0
  fi

  return 0
}

# Verifica se un container Docker esiste.
container_exists() {
  local name="$1"
  docker ps -a --format '{{.Names}}' | grep -qx "$name"
}

# Verifica se un container Docker è in esecuzione.
container_is_running() {
  local name="$1"
  [[ "$(docker inspect -f '{{.State.Running}}' "$name" 2>/dev/null || echo false)" == "true" ]]
}

# Ferma un PID con SIGTERM e poi SIGKILL se serve.
stop_pid_gracefully() {
  local pid="$1"
  local label="$2"

  if ! kill -0 "$pid" >/dev/null 2>&1; then
    warn "$label PID $pid is not running"
    return 1
  fi

  log "Stopping $label PID $pid"
  kill -15 "$pid" >/dev/null 2>&1 || true
  sleep 1

  if kill -0 "$pid" >/dev/null 2>&1; then
    warn "$label still running, forcing stop"
    kill -9 "$pid" >/dev/null 2>&1 || true
    sleep 1
  fi

  if kill -0 "$pid" >/dev/null 2>&1; then
    error "Unable to stop $label PID $pid"
    return 1
  fi

  log "$label stopped"
  return 0
}

# Ferma FastAPI usando prima il PID file.
stop_fastapi() {
  if [[ -f "$UVICORN_PID_FILE" ]]; then
    local pid
    pid="$(cat "$UVICORN_PID_FILE" 2>/dev/null || true)"

    if [[ -n "${pid:-}" ]] && [[ "$pid" =~ ^[0-9]+$ ]]; then
      if stop_pid_gracefully "$pid" "FastAPI"; then
        rm -f "$UVICORN_PID_FILE"
        return 0
      fi
    fi

    warn "PID file exists but is stale or invalid"
    rm -f "$UVICORN_PID_FILE"
  fi

  local pids
  pids="$(get_port_pids "$FASTAPI_PORT")"

  if [[ -z "$pids" ]]; then
    log "FastAPI not running on port $FASTAPI_PORT"
    return 0
  fi

  warn "No valid PID file found; falling back to port-based stop"
  while IFS= read -r pid; do
    [[ -n "$pid" ]] || continue
    stop_pid_gracefully "$pid" "Process on port $FASTAPI_PORT" || true
  done <<< "$pids"
}

# Ferma Qdrant se il container è attivo.
stop_qdrant() {
  if ! have_cmd docker; then
    warn "Docker not available; skipping Qdrant"
    return 0
  fi

  if ! docker info >/dev/null 2>&1; then
    warn "Docker daemon not reachable; skipping Qdrant"
    return 0
  fi

  if ! container_exists "$QDRANT_CONTAINER"; then
    log "Qdrant container not created: $QDRANT_CONTAINER"
    return 0
  fi

  if container_is_running "$QDRANT_CONTAINER"; then
    log "Stopping Qdrant container: $QDRANT_CONTAINER"
    if docker stop "$QDRANT_CONTAINER" >/dev/null 2>&1; then
      log "Qdrant stopped"
    elif sudo -n docker stop "$QDRANT_CONTAINER" >/dev/null 2>&1; then
      log "Qdrant stopped"
    else
      error "Unable to stop Qdrant container"
      return 1
    fi
  else
    log "Qdrant already stopped"
  fi
}

# Ferma Ollama se il servizio è attivo.
stop_ollama() {
  if ! have_cmd systemctl; then
    warn "systemctl not available; skipping Ollama"
    return 0
  fi

  if systemctl --user is-active --quiet ollama 2>/dev/null; then
    log "Stopping Ollama user service"
    if systemctl --user stop ollama >/dev/null 2>&1; then
      log "Ollama stopped"
      return 0
    fi
  fi

  if systemctl is-active --quiet ollama 2>/dev/null; then
    log "Stopping Ollama system service"
    if sudo -n systemctl stop ollama >/dev/null 2>&1; then
      log "Ollama stopped"
      return 0
    else
      warn "Could not stop Ollama automatically without sudo prompt"
      return 0
    fi
  fi

  log "Ollama already stopped"
}

# Esegue lo shutdown del progetto.
main() {
  log "CC Assistant shutdown"
  log "Project root: $PROJECT_ROOT"
  echo

  [[ -d "$PROJECT_ROOT" ]] || {
    error "Project root not found: $PROJECT_ROOT"
    exit 1
  }

  cd "$PROJECT_ROOT"
  load_env_file

  stop_fastapi
  stop_qdrant
  stop_ollama

  echo
  log "Shutdown completed"
}

main "$@"
