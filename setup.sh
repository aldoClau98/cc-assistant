#!/usr/bin/env bash
set -euo pipefail

# ============================================================
# setup.sh
# ============================================================
# Changelog sintetico
# v1.0
# - Bootstrap base progetto.
# - Creazione .venv e installazione dipendenze.
# - Creazione db SQLite e cartelle locali.
#
# v2.0
# - Aggiunti check Docker, Ollama e Qdrant.
# - Aggiunta creazione .env con default interni.
# - Migliorati i messaggi di log.
#
# v3.0
# - Aggiunto supporto a .env.example.
# - Se .env manca, viene creato dal template condiviso.
# - Root progetto resa dinamica.
#
# v4.0
# - Rafforzato il controllo della virtualenv.
# - Se .venv esiste ma è rotta o senza pip, viene ricreata.
# - Aggiunto controllo esplicito su pip dentro .venv.
# - Corretti i riferimenti finali a start.sh.
#
# v5.0
# - Aggiunto handling esplicito per fallimento di python -m venv.
# - Migliorati i messaggi guidati per Ubuntu / python3-venv.
# - Aggiunti commenti essenziali sulla logica di business.
# - Resa più difensiva la bootstrap sequence.
# ============================================================

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR" && pwd)"

VENV_DIR="$PROJECT_ROOT/.venv"
REQ_FILE="$PROJECT_ROOT/requirements.txt"
ENV_FILE="$PROJECT_ROOT/.env"
ENV_EXAMPLE_FILE="$PROJECT_ROOT/.env.example"
QDRANT_DIR="$PROJECT_ROOT/qdrant_storage"
DB_DIR="$PROJECT_ROOT/db"
DB_FILE="$DB_DIR/app.sqlite"

log() { printf '[setup] %s\n' "$1"; }
warn() { printf '[setup][warning] %s\n' "$1"; }
error() { printf '[setup][error] %s\n' "$1" >&2; }

have_cmd() {
  command -v "$1" >/dev/null 2>&1
}

ensure_dir() {
  local dir="$1"

  if [[ -d "$dir" ]]; then
    log "Directory already present: $(basename "$dir")"
  else
    mkdir -p "$dir"
    log "Created directory: $(basename "$dir")"
  fi
}

create_env_if_missing() {
  # Business logic:
  # - .env.example è il template condiviso nel repository.
  # - .env è il file reale locale della macchina dello sviluppatore.
  # - Se .env manca, proviamo a generarlo dal template.
  if [[ -f "$ENV_FILE" ]]; then
    log ".env already present"
    return 0
  fi

  if [[ -f "$ENV_EXAMPLE_FILE" ]]; then
    cp "$ENV_EXAMPLE_FILE" "$ENV_FILE"
    log "Created .env from .env.example"
    warn "Review .env before starting the project"
    return 0
  fi

  cat > "$ENV_FILE" <<'EOF'
APP_NAME=cc-assistant
FASTAPI_HOST=127.0.0.1
FASTAPI_PORT=8000
QDRANT_CONTAINER=qdrant
QDRANT_HOST=127.0.0.1
QDRANT_PORT=6333
OLLAMA_HOST=127.0.0.1
OLLAMA_PORT=11434
EOF

  log "Created .env with internal defaults"
}

prepare_local_data() {
  ensure_dir "$DB_DIR"

  if [[ ! -f "$DB_FILE" ]]; then
    touch "$DB_FILE"
    log "Created SQLite database file"
  else
    log "SQLite database file already present"
  fi
}

check_and_prepare_python() {
  if ! have_cmd python3; then
    error "python3 not found"
    error "Install Python before running setup"
    exit 1
  fi

  if [[ ! -f "$REQ_FILE" ]]; then
    error "requirements.txt not found"
    exit 1
  fi

  if [[ ! -s "$REQ_FILE" ]]; then
    error "requirements.txt is empty"
    exit 1
  fi

  log "requirements.txt found"

  # Business logic:
  # - Una .venv esistente non è automaticamente affidabile.
  # - La consideriamo valida solo se python e pip funzionano davvero.
  if [[ -x "$VENV_DIR/bin/python" ]]; then
    if "$VENV_DIR/bin/python" -m pip --version >/dev/null 2>&1; then
      local venv_version
      venv_version="$("$VENV_DIR/bin/python" --version 2>&1 | awk '{print $2}')"
      log "Existing virtual environment detected"
      log "Python in .venv: $venv_version"

      if have_cmd python3.11; then
        log "Preferred Python 3.11 is available on system"
      else
        warn "Python 3.11 not found; using existing virtualenv with Python $venv_version"
      fi
    else
      warn "Existing virtual environment is broken (pip missing); recreating .venv"
      rm -rf "$VENV_DIR"
    fi
  fi

  if [[ ! -x "$VENV_DIR/bin/python" ]]; then
    local pybin="python3"
    local pyver

    if have_cmd python3.11; then
      pybin="python3.11"
      pyver="$($pybin --version 2>&1 | awk '{print $2}')"
      log "Creating virtual environment with preferred Python $pyver"
    else
      pyver="$(python3 --version 2>&1 | awk '{print $2}')"
      warn "Python 3.11 not found; creating virtualenv with Python $pyver"
    fi

    if ! "$pybin" -m venv "$VENV_DIR"; then
      error "Failed to create virtual environment with $pybin"
      error "On Ubuntu install venv support with: sudo apt install python3-venv"
      exit 1
    fi
  fi

  if ! "$VENV_DIR/bin/python" -m pip --version >/dev/null 2>&1; then
    error "pip is not available inside .venv"
    error "On Ubuntu install venv support with: sudo apt install python3-venv"
    exit 1
  fi

  if [[ ! -x "$VENV_DIR/bin/pip" ]]; then
    error "pip executable not found inside .venv"
    exit 1
  fi

  log "Installing Python dependencies"
  "$VENV_DIR/bin/python" -m pip install --upgrade pip >/dev/null
  "$VENV_DIR/bin/pip" install -r "$REQ_FILE"
}

check_docker() {
  if ! have_cmd docker; then
    warn "Docker not installed or not in PATH"
    return 0
  fi

  log "Docker command available"

  if docker info >/dev/null 2>&1; then
    log "Docker daemon reachable"
  else
    warn "Docker CLI is available but the daemon is not reachable"
  fi

  if groups "$USER" 2>/dev/null | grep -q '\bdocker\b'; then
    log "User is in docker group"
  else
    warn "User is not in docker group"
  fi
}

check_ollama_models() {
  if ! have_cmd curl; then
    warn "curl not installed; Ollama model check skipped"
    return 0
  fi

  if ! curl -fsS http://127.0.0.1:11434/api/tags >/tmp/ollama-tags.json 2>/dev/null; then
    warn "Ollama is installed but the local API is not reachable"
    return 0
  fi

  if grep -Eq '"models"[[:space:]]*:[[:space:]]*\[[[:space:]]*\]' /tmp/ollama-tags.json; then
    warn "Ollama is reachable but no local models are loaded"
  else
    log "Ollama model list available"
  fi

  rm -f /tmp/ollama-tags.json
}

check_qdrant_dir() {
  ensure_dir "$QDRANT_DIR"

  if [[ -d "$QDRANT_DIR" ]]; then
    log "Qdrant storage directory ready"
  fi
}

check_qdrant_reachability() {
  if ! have_cmd curl; then
    warn "curl not installed; Qdrant reachability check skipped"
    return 0
  fi

  if curl -fsS http://127.0.0.1:6333/readyz >/dev/null 2>&1; then
    log "Qdrant is reachable on localhost:6333"
  else
    warn "Qdrant is not reachable now; start.sh will handle runtime startup"
  fi
}

main() {
  log "Project root: $PROJECT_ROOT"

  check_and_prepare_python
  prepare_local_data
  create_env_if_missing
  check_docker
  check_ollama_models
  check_qdrant_dir
  check_qdrant_reachability

  log "Bootstrap completed"
  log "Next step: run ./start.sh"
}

main "$@"
