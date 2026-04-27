#!/usr/bin/env bash
set -euo pipefail

# ============================================================
# stop
# ============================================================
# Version list / problemi risolti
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
# ============================================================

# Risolve la root del progetto dalla posizione dello script.
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR" && pwd)"

# Config runtime di default.
QDRANT_CONTAINER="qdrant"
FASTAPI_PORT="8000"

log() { printf '[stop] %s\n' "$1"; }
warn() { printf '[stop][warning] %s\n' "$1"; }
error() { printf '[stop][error] %s\n' "$1" >&2; }

# Carica .env se presente e applica fallback sicuri.
load_env_file() {
  local env_file="$PROJECT_ROOT/.env"

  if [[ -f "$env_file" ]]; then
    set -a
    # shellcheck disable=SC1090
    source "$env_file"
    set +a
    log ".env loaded"
  else
    warn ".env not found; using internal defaults"
  fi

  FASTAPI_PORT="${FASTAPI_PORT:-8000}"
  QDRANT_CONTAINER="${QDRANT_CONTAINER:-qdrant}"
}

# Ritorna i PID che ascoltano sulla porta indicata.
# Prima prova con lsof, poi con ss.
get_port_pids() {
  local port="$1"

  if command -v lsof >/dev/null 2>&1; then
    lsof -ti tcp:"$port" 2>/dev/null || true
    return 0
  fi

  if command -v ss >/dev/null 2>&1; then
    ss -ltnp 2>/dev/null | grep -E "(^|:)$port\\b" | sed -n 's/.*pid=\\([0-9]\\+\\).*/\\1/p' | sort -u || true
    return 0
  fi

  return 0
}

# Ferma FastAPI con SIGTERM e, se serve, SIGKILL.
stop_fastapi() {
  local pids
  pids="$(get_port_pids "$FASTAPI_PORT")"

  if [[ -z "$pids" ]]; then
    log "FastAPI not running on port $FASTAPI_PORT"
    return 0
  fi

  log "Stopping FastAPI on port $FASTAPI_PORT"
  echo "$pids" | xargs -r kill -15 || true
  sleep 1

  pids="$(get_port_pids "$FASTAPI_PORT")"
  if [[ -n "$pids" ]]; then
    warn "FastAPI still running, forcing stop"
    echo "$pids" | xargs -r kill -9 || true
  fi

  log "FastAPI stopped"
}

# Ferma Qdrant se il container è in esecuzione.
# Se docker stop fallisce per permessi, prova con sudo.
stop_qdrant() {
  if ! command -v docker >/dev/null 2>&1; then
    warn "Docker not available; skipping Qdrant"
    return 0
  fi

  if docker ps --format '{{.Names}}' | grep -qx "$QDRANT_CONTAINER"; then
    log "Stopping Qdrant container: $QDRANT_CONTAINER"
    if docker stop "$QDRANT_CONTAINER" >/dev/null 2>&1; then
      log "Qdrant stopped"
    else
      warn "docker stop failed without sudo, retrying with sudo"
      if sudo docker stop "$QDRANT_CONTAINER" >/dev/null 2>&1; then
        log "Qdrant stopped"
      else
        error "Unable to stop Qdrant container"
      fi
    fi
  else
    log "Qdrant already stopped"
  fi
}

# Ferma Ollama solo se il servizio è attivo.
stop_ollama() {
  if ! command -v systemctl >/dev/null 2>&1; then
    warn "systemctl not available; skipping Ollama"
    return 0
  fi

  if systemctl is-active --quiet ollama; then
    log "Stopping Ollama service"
    sudo systemctl stop ollama
    log "Ollama stopped"
  else
    log "Ollama already stopped"
  fi
}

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
