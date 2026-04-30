#!/usr/bin/env bash
set -euo pipefail

# ============================================================
# setup.sh
# ============================================================
# Changelog sintetico
# v1.0
# - Bootstrap base del progetto con virtualenv, db e .env.
#
# v2.0
# - Aggiunti controlli Docker, Qdrant e Ollama.
# - Aggiunti warning più leggibili per onboarding.
#
# v3.0
# - Rimossi i path assoluti e resa portabile la root del progetto.
# - Aggiunto supporto a .env.example.
# - Migliorata la creazione del virtualenv.
#
# v4.0
# - Corretto il controllo su Ollama distinguendo installazione e API.
# - Aggiunta installazione automatica di Ollama se mancante.
# - Corretto il riferimento finale a ./start.sh.
#
# v5.0
# - Aggiunta preparazione automatica di Python su Ubuntu.
# - Aggiunti controlli espliciti per python3, python3-venv e pip.
# - Migliorato il controllo Docker con stati distinti.
# - Ripulita la struttura del file e aggiunti commenti essenziali.
# ============================================================

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR" && pwd)"

VENV_DIR="$PROJECT_ROOT/.venv"
REQ_FILE="$PROJECT_ROOT/requirements.txt"
ENV_FILE="$PROJECT_ROOT/.env"
ENV_EXAMPLE_FILE="$PROJECT_ROOT/.env.example"
QDRANT_DIR="$PROJECT_ROOT/qdrant_storage"
DB_DIR="$PROJECT_ROOT/db"
DB_FILE="$PROJECT_ROOT/db/app.sqlite"

OLLAMA_HOST="127.0.0.1"
OLLAMA_PORT="11434"
QDRANT_HOST="127.0.0.1"
QDRANT_PORT="6333"

log() { printf '[setup] %s\n' "$1"; }
warn() { printf '[setup][warning] %s\n' "$1"; }
error() { printf '[setup][error] %s\n' "$1" >&2; }

# Verifica se un comando esiste.
have_cmd() {
  command -v "$1" >/dev/null 2>&1
}

# Verifica se apt è disponibile.
have_apt() {
  command -v apt-get >/dev/null 2>&1
}

# Crea una directory se manca.
ensure_dir() {
  local dir="$1"

  if [[ -d "$dir" ]]; then
    log "Directory already present: $(basename "$dir")"
  else
    mkdir -p "$dir"
    log "Created directory: $(basename "$dir")"
  fi
}

# Installa pacchetti di sistema via apt.
apt_install_packages() {
  local packages=("$@")

  if ! have_apt; then
    error "apt-get not available; cannot install system packages automatically"
    exit 1
  fi

  log "Updating apt package index"
  sudo apt-get update -y >/dev/null

  log "Installing system packages: ${packages[*]}"
  sudo apt-get install -y "${packages[@]}"
}

# Crea .env se non esiste.
create_env_if_missing() {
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
QDRANT_GRPC_PORT=6334
OLLAMA_HOST=127.0.0.1
OLLAMA_PORT=11434
EOF

  log "Created .env with internal defaults"
  warn "Review .env before starting the project"
}

# Prepara Python di sistema su Ubuntu.
ensure_python_system() {
  if ! have_cmd python3; then
    warn "python3 not found; attempting installation"
    apt_install_packages python3
  fi

  if ! python3 -m venv --help >/dev/null 2>&1; then
    warn "python3 venv module not available; attempting installation"
    apt_install_packages python3-venv
  fi

  if ! python3 -m pip --version >/dev/null 2>&1; then
    warn "python3 pip not available; attempting installation"
    apt_install_packages python3-pip
  fi

  log "System python3 available: $(python3 --version 2>&1 | awk '{print $2}')"
}

# Prepara il virtualenv del progetto.
setup_project_venv() {
  if [[ ! -f "$REQ_FILE" ]]; then
    error "requirements.txt not found"
    exit 1
  fi

  log "requirements.txt found"

  if [[ -x "$VENV_DIR/bin/python" ]]; then
    local venv_version
    venv_version="$("$VENV_DIR/bin/python" --version 2>&1 | awk '{print $2}')"
    log "Existing virtual environment detected"
    log "Python in .venv: $venv_version"
  else
    if have_cmd python3.11; then
      log "Creating virtual environment with preferred Python $(python3.11 --version 2>&1 | awk '{print $2}')"
      python3.11 -m venv "$VENV_DIR"
    else
      warn "Python 3.11 not found; creating virtualenv with system python3"
      python3 -m venv "$VENV_DIR"
    fi
  fi

  log "Upgrading pip inside .venv"
  "$VENV_DIR/bin/python" -m pip install --upgrade pip >/dev/null

  log "Installing Python dependencies from requirements.txt"
  "$VENV_DIR/bin/python" -m pip install -r "$REQ_FILE"
}

# Controlla Docker e il daemon locale.
check_docker() {
  if ! have_cmd docker; then
    warn "Docker not installed or not in PATH"
    warn "If Docker is not installed, use the official Docker Engine package from Docker's apt repository, not the snap version, to avoid AppArmor and bind-mount issues"
    warn "Install Docker Engine first: https://docs.docker.com/engine/install/ubuntu/"
    return 0
  fi

  log "Docker command available"

  if docker info >/dev/null 2>&1; then
    log "Docker daemon reachable"
  else
    warn "Docker is installed but the daemon is not reachable"
    warn "Check with: systemctl status docker --no-pager"
    return 0
  fi

  if groups "$USER" 2>/dev/null | grep -q '\bdocker\b'; then
    log "User is in docker group"
  else
    warn "User is not in docker group"
    warn "Run: sudo usermod -aG docker \$USER"
    warn "Then log out and log back in"
  fi
}

# Installa Ollama se manca.
install_ollama_if_missing() {
  if have_cmd ollama; then
    log "Ollama command available"
    return 0
  fi

  warn "Ollama not installed; attempting automatic installation"

  if ! have_cmd curl; then
    error "curl is required to install Ollama"
    exit 1
  fi

  if curl -fsSL https://ollama.com/install.sh | sh; then
    log "Ollama installed"
  else
    error "Automatic Ollama installation failed"
    error "Install manually: curl -fsSL https://ollama.com/install.sh | sh"
    exit 1
  fi
}

# Controlla stato binario, API e modelli di Ollama.
check_ollama() {
  local ollama_tags_url="http://${OLLAMA_HOST}:${OLLAMA_PORT}/api/tags"
  local tmp_file
  tmp_file="$(mktemp)"

  if ! have_cmd ollama; then
    warn "Ollama command not found after installation step"
    rm -f "$tmp_file"
    return 0
  fi

  log "Ollama command available"

  if ! have_cmd curl; then
    warn "curl not installed; Ollama API check skipped"
    rm -f "$tmp_file"
    return 0
  fi

  if ! curl -fsS "$ollama_tags_url" >"$tmp_file" 2>/dev/null; then
    warn "Ollama is installed but the local API is not reachable"
    warn "start.sh will handle runtime startup"
    rm -f "$tmp_file"
    return 0
  fi

  log "Ollama API reachable"

  if grep -Eq '"models"[[:space:]]*:[[:space:]]*\[[[:space:]]*\]' "$tmp_file"; then
    warn "Ollama is reachable but no local models are loaded"
  else
    log "Ollama model list available"
  fi

  rm -f "$tmp_file"
}

# Prepara la directory di storage di Qdrant.
check_qdrant_dir() {
  ensure_dir "$QDRANT_DIR"
  log "Qdrant storage directory ready"
}

# Controlla se Qdrant è già raggiungibile.
check_qdrant_reachability() {
  local qdrant_ready_url="http://${QDRANT_HOST}:${QDRANT_PORT}/readyz"

  if ! have_cmd curl; then
    warn "curl not installed; Qdrant reachability check skipped"
    return 0
  fi

  if curl -fsS "$qdrant_ready_url" >/dev/null 2>&1; then
    log "Qdrant is reachable on ${QDRANT_HOST}:${QDRANT_PORT}"
  else
    warn "Qdrant is not reachable now; start.sh will handle runtime startup"
  fi
}

# Prepara la directory db e il file SQLite.
prepare_database() {
  ensure_dir "$DB_DIR"

  if [[ -f "$DB_FILE" ]]; then
    log "SQLite database file already present"
  else
    touch "$DB_FILE"
    log "Created SQLite database file"
  fi
}

# Esegue il bootstrap del progetto.
main() {
  log "Project root: $PROJECT_ROOT"

  ensure_python_system
  setup_project_venv
  prepare_database
  create_env_if_missing
  check_docker
  install_ollama_if_missing
  check_ollama
  check_qdrant_dir
  check_qdrant_reachability

  log "Bootstrap completed"
  log "Next step: run ./start.sh"
}

main "$@"
