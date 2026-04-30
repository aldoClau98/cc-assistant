#!/usr/bin/env bash
set -euo pipefail

# ============================================================
# status.sh
# ============================================================
# Changelog sintetico
# v1.0
# - Stato base di Docker, Qdrant, Ollama e FastAPI.
#
# v2.0
# - Aggiunto check di readiness per Qdrant e Ollama.
# - Aggiunto controllo porta FastAPI con lsof/ss.
# - Migliorati i messaggi di stato.
#
# v3.0
# - Aggiunto caricamento opzionale di .env.
# - Aggiunto check del virtualenv e della versione Python.
# - Aggiunto report più verboso con sezioni separate.
#
# v4.0
# - Rimossi i path assoluti e resa portabile la root del progetto.
# - Aggiunti controlli di robustezza per falsi positivi.
# - Aggiunto riepilogo finale con esito globale.
# - Aggiunti commenti essenziali e log coerenti con start/stop.
#
# v5.0
# - Allineato il controllo Qdrant al nuovo start.sh.
# - Distinti i casi: container assente, fermo o running.
# - Ridotti i falsi fail quando i servizi non sono ancora stati avviati.
# - Ripulita la struttura del file e chiuse correttamente tutte le funzioni.
#
# v6.0
# - Allineato il verbose al nuovo flusso setup/start/stop.
# - Distinti i warning dai fail sui servizi non ancora avviati.
# - Resi più chiari i controlli su Python, Docker, Ollama e FastAPI.
# ============================================================

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR" && pwd)"
VENV_PATH="$PROJECT_ROOT/.venv"
REQ_FILE="$PROJECT_ROOT/requirements.txt"
ENV_FILE="$PROJECT_ROOT/.env"
ENV_EXAMPLE_FILE="$PROJECT_ROOT/.env.example"

QDRANT_CONTAINER="qdrant"
FASTAPI_APP="app.api.main:app"
FASTAPI_HOST="127.0.0.1"
FASTAPI_PORT="8000"
QDRANT_HOST="127.0.0.1"
QDRANT_PORT="6333"
OLLAMA_HOST="127.0.0.1"
OLLAMA_PORT="11434"

QDRANT_READY_URL=""
OLLAMA_TAGS_URL=""
BACKEND_ROOT_URL=""

pass_count=0
fail_count=0
warn_count=0

log() { printf '[status] %s\n' "$1"; }
warn() { printf '[status][warning] %s\n' "$1"; }
error() { printf '[status][error] %s\n' "$1" >&2; }

# Conta un controllo riuscito.
pass() {
  log "$1"
  pass_count=$((pass_count + 1))
}

# Conta un controllo fallito.
fail() {
  error "$1"
  fail_count=$((fail_count + 1))
}

# Conta un controllo con avviso.
note() {
  warn "$1"
  warn_count=$((warn_count + 1))
}

# Verifica se un comando esiste.
have_cmd() {
  command -v "$1" >/dev/null 2>&1
}

# Verifica un endpoint HTTP.
check_http() {
  curl -fsS "$1" >/dev/null 2>&1
}

# Controlla se una porta è occupata.
port_in_use() {
  local port="$1"

  if have_cmd lsof; then
    lsof -ti tcp:"$port" >/dev/null 2>&1
    return $?
  fi

  if have_cmd ss; then
    ss -ltn | awk '{print $4}' | grep -Eq "(^|:)$port$"
    return $?
  fi

  return 1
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

# Stampa l'intestazione iniziale.
print_header() {
  echo "==> CC Assistant | status"
  echo
}

# Stampa il titolo di una sezione.
section() {
  echo
  log "$1"
}

# Carica .env e applica fallback.
load_env_file() {
  if [[ -f "$ENV_FILE" ]]; then
    set -a
    # shellcheck disable=SC1090
    source "$ENV_FILE"
    set +a
    pass ".env loaded"
  else
    note ".env not found; using internal defaults"
  fi

  FASTAPI_APP="${FASTAPI_APP:-app.api.main:app}"
  FASTAPI_HOST="${FASTAPI_HOST:-127.0.0.1}"
  FASTAPI_PORT="${FASTAPI_PORT:-8000}"
  QDRANT_CONTAINER="${QDRANT_CONTAINER:-qdrant}"
  QDRANT_HOST="${QDRANT_HOST:-127.0.0.1}"
  QDRANT_PORT="${QDRANT_PORT:-6333}"
  OLLAMA_HOST="${OLLAMA_HOST:-127.0.0.1}"
  OLLAMA_PORT="${OLLAMA_PORT:-11434}"

  QDRANT_READY_URL="http://${QDRANT_HOST}:${QDRANT_PORT}/readyz"
  OLLAMA_TAGS_URL="http://${OLLAMA_HOST}:${OLLAMA_PORT}/api/tags"
  BACKEND_ROOT_URL="http://${FASTAPI_HOST}:${FASTAPI_PORT}/"
}

# Controlla file e cartelle principali del progetto.
check_project_basics() {
  section "Project basics"

  if [[ -d "$PROJECT_ROOT" ]]; then
    pass "Project root: $PROJECT_ROOT"
  else
    fail "Project root not found: $PROJECT_ROOT"
  fi

  if [[ -f "$REQ_FILE" ]]; then
    pass "requirements.txt found"
  else
    fail "requirements.txt missing"
  fi

  if [[ -f "$ENV_EXAMPLE_FILE" ]]; then
    pass ".env.example found"
  else
    fail ".env.example missing"
  fi

  if [[ -f "$ENV_FILE" ]]; then
    pass ".env found"
  else
    note ".env missing"
  fi

  if [[ -d "$VENV_PATH" && -x "$VENV_PATH/bin/python" ]]; then
    local venv_version
    venv_version="$("$VENV_PATH/bin/python" --version 2>&1 | awk '{print $2}')"
    pass "Virtualenv ready: Python $venv_version"
  else
    fail "Virtualenv missing or incomplete"
  fi
}

# Controlla Python di sistema e pip nel virtualenv.
check_python_runtime() {
  section "Python runtime"

  if have_cmd python3; then
    pass "System python3 available: $(python3 --version 2>&1 | awk '{print $2}')"
  else
    fail "System python3 missing"
  fi

  if have_cmd python3.11; then
    pass "python3.11 available: $(python3.11 --version 2>&1 | awk '{print $2}')"
  else
    note "python3.11 not installed; using pragmatic setup"
  fi

  if [[ -x "$VENV_PATH/bin/python" ]]; then
    if "$VENV_PATH/bin/python" -m pip --version >/dev/null 2>&1; then
      local pip_version
      pip_version="$("$VENV_PATH/bin/python" -m pip --version 2>/dev/null | awk '{print $2}')"
      pass "pip inside .venv is available: $pip_version"
    else
      fail "pip inside .venv not available"
    fi
  else
    fail "Virtualenv python not available"
  fi
}

# Controlla la disponibilità di Docker.
check_docker() {
  section "Docker"

  if ! have_cmd docker; then
    fail "Docker command not found"
    note "Use Docker Engine from the official apt repository, not the snap version, to avoid AppArmor and bind-mount issues"
    return 0
  fi

  pass "Docker command available"

  if docker info >/dev/null 2>&1; then
    pass "Docker daemon reachable"
  else
    fail "Docker daemon not reachable"
    return 0
  fi

  if docker ps --format '{{.Names}}' >/dev/null 2>&1; then
    pass "Docker ps works"
  else
    fail "Docker ps failed"
  fi
}

# Controlla stato e reachability di Qdrant.
check_qdrant() {
  section "Qdrant"

  if ! have_cmd docker; then
    fail "Docker unavailable, Qdrant cannot be checked"
    return 0
  fi

  if ! docker info >/dev/null 2>&1; then
    fail "Docker daemon unavailable, Qdrant cannot be checked"
    return 0
  fi

  if container_is_running "$QDRANT_CONTAINER"; then
    pass "Qdrant container running: $QDRANT_CONTAINER"
  elif container_exists "$QDRANT_CONTAINER"; then
    note "Qdrant container exists but is stopped: $QDRANT_CONTAINER"
  else
    note "Qdrant container not created yet: $QDRANT_CONTAINER"
  fi

  if have_cmd curl; then
    if check_http "$QDRANT_READY_URL"; then
      pass "Qdrant readiness OK: $QDRANT_READY_URL"
    else
      note "Qdrant readiness not available now: $QDRANT_READY_URL"
    fi
  else
    note "curl not available for Qdrant readiness check"
  fi
}

# Controlla stato servizio e API di Ollama.
check_ollama() {
  section "Ollama"

  if have_cmd systemctl; then
    if systemctl is-active --quiet ollama; then
      pass "Ollama service active"
    else
      note "Ollama service not active"
    fi
  else
    note "systemctl not available to check Ollama service"
  fi

  if have_cmd curl; then
    if check_http "$OLLAMA_TAGS_URL"; then
      pass "Ollama API OK: $OLLAMA_TAGS_URL"
    else
      note "Ollama API not responding now: $OLLAMA_TAGS_URL"
    fi
  else
    note "curl not available for Ollama API check"
  fi
}

# Controlla porta e endpoint del backend FastAPI.
check_fastapi() {
  section "FastAPI"

  if port_in_use "$FASTAPI_PORT"; then
    pass "Port $FASTAPI_PORT is in use"
  else
    note "Port $FASTAPI_PORT is free"
  fi

  if have_cmd curl; then
    if check_http "$BACKEND_ROOT_URL"; then
      pass "Backend root endpoint OK: $BACKEND_ROOT_URL"
    else
      note "Backend root endpoint not responding now: $BACKEND_ROOT_URL"
    fi
  else
    note "curl not available for backend HTTP check"
  fi
}

# Stampa il riepilogo finale.
print_summary() {
  section "Summary"
  echo "Passed : $pass_count"
  echo "Warnings: $warn_count"
  echo "Failed : $fail_count"
  echo

  if [[ "$fail_count" -gt 0 ]]; then
    error "Status check failed"
    exit 1
  fi

  log "Status check passed"
}

# Esegue tutti i controlli in ordine.
main() {
  print_header
  load_env_file
  check_project_basics
  check_python_runtime
  check_docker
  check_qdrant
  check_ollama
  check_fastapi
  print_summary
}

main "$@"
