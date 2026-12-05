#!/usr/bin/env bash
# Local development and evaluation commands for AntiBocor.
set -Eeuo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"
ROOT=$PWD
COMPOSE=(docker compose -f "$ROOT/compose.yaml")

usage() {
  cat <<'HELP'
AntiBocor local management

Usage: ./manage.sh COMMAND [arguments]

  setup             Install locked dependencies and initialize the database once
  dev               Start the database, API and web app on localhost (Ctrl+C stops apps)
  db-up             Start and initialize PostgreSQL without clearing data
  db-down           Stop PostgreSQL, keeping the database volume
  status            Show database and local API status
  models [pull]     List local models; pull the configured models only when requested
  embeddings pull   Download and verify the pinned local ONNX embedding model
  backup [directory] Save a database snapshot and artifact archive (API stopped)
  check             Check Python imports, TypeScript and the frontend build
  test              Run backend and frontend unit/integration tests
  e2e [args...]     Run browser tests (install Chromium first if needed)
  browser-install   Install Playwright's Chromium
  eval NAME         Run containment, studio-gates, forensics, forensics-holdout, forensics-capture, capture-kit, local-first, studio or network-scale
  reset             Stop the API first; recreate the database with only the quick scenario
  clean             Remove disposable build and test caches, not data or dependencies
  help              Show this help

The app has no authentication. Use synthetic or authorized public data only.
HELP
}

need() {
  command -v "$1" >/dev/null 2>&1 || { printf 'Missing required command: %s\n' "$1" >&2; exit 1; }
}

require_env() {
  [[ -f .env ]] || { printf 'Missing .env. Run ./manage.sh setup first.\n' >&2; exit 1; }
}

api() { (cd "$ROOT/apps/api" && uv run --locked "$@"); }
web() { (cd "$ROOT/apps/web" && pnpm "$@"); }

start_postgres() {
  require_env
  need docker
  "${COMPOSE[@]}" up -d --wait
}

start_db() {
  need uv
  start_postgres
  # Bootstrap creates and migrates the database without ever resetting existing
  # records. Only a database without scenarios gets the quick scenario.
  api python - <<'PY'
import os
import socket

from alembic.util import CommandError

from antibocor.api import state
from antibocor.persistence import db, repository

port = int(os.environ.get("ANTIBOCOR_API_PORT", "8000"))
with socket.socket() as sock:
    sock.settimeout(0.5)
    listening = sock.connect_ex(("127.0.0.1", port)) == 0
if listening:
    if not db.status()["migrated"]:
        raise SystemExit("The API port is occupied and the database is not ready; stop the API before migrating.")
else:
    db.create_database()
    try:
        db.migrate()
    except CommandError:
        raise SystemExit("The database schema is from an earlier version. Stop the API, then run ./manage.sh reset (it recreates the database and deletes the synthetic data).")
with db.lock, db.Session() as session:
    if not repository.scenarios(session):
        if listening:
            raise SystemExit("The database has no scenario and the API port is occupied; stop the API before seeding.")
        state.seed_database(session)
        session.commit()
        print("Initialized the quick synthetic scenario.")
    else:
        print("Existing scenarios preserved.")
PY
}

start_dev() {
  need pnpm
  start_db
  local api_port=${ANTIBOCOR_API_PORT:-8000}
  local web_port=${ANTIBOCOR_WEB_PORT:-5173}
  export API_PROXY_TARGET="http://127.0.0.1:$api_port"
  printf 'API: http://127.0.0.1:%s  Web: http://127.0.0.1:%s\n' "$api_port" "$web_port"
  printf 'Ctrl+C stops the API and web app; PostgreSQL remains running.\n'
  (cd "$ROOT/apps/api" && exec .venv/bin/uvicorn antibocor.api.main:app --host 127.0.0.1 --port "$api_port") &
  local api_pid=$!
  (cd "$ROOT/apps/web" && exec ./node_modules/.bin/vite --host 127.0.0.1 --port "$web_port" --strictPort) &
  local web_pid=$!
  cleanup_dev() {
    kill "$api_pid" "$web_pid" 2>/dev/null || true
    wait "$api_pid" "$web_pid" 2>/dev/null || true
  }
  trap cleanup_dev EXIT
  trap 'exit 130' INT
  trap 'exit 143' TERM
  local status=0
  wait -n "$api_pid" "$web_pid" || status=$?
  cleanup_dev
  trap - EXIT INT TERM
  return "$status"
}

command_name=${1:-help}
if (($#)); then shift; fi
case "$command_name" in
  help|-h|--help) usage ;;
  setup)
    need uv; need pnpm; need docker
    if [[ ! -f .env ]]; then
      (umask 077; cp .env.example .env)
      printf 'Created .env from .env.example.\n'
    fi
    (cd apps/api && uv sync --locked --python 3.12)
    web install --frozen-lockfile
    start_db
    ;;
  dev) start_dev ;;
  db-up) start_db ;;
  db-down) require_env; need docker; "${COMPOSE[@]}" stop db ;;
  status)
    require_env; need docker
    "${COMPOSE[@]}" ps
    api_port=${ANTIBOCOR_API_PORT:-8000}
    if command -v curl >/dev/null 2>&1 && curl --silent --show-error --fail --max-time 4 "http://127.0.0.1:$api_port/api/health" 2>/dev/null; then
      printf '\n'
    else
      printf 'API is not responding on 127.0.0.1:%s.\n' "$api_port"
    fi
    ;;
  models)
    require_env; need uv; need ollama
    model_config=$(api python -c 'from antibocor import settings; from antibocor.studio import ollama; print(ollama.endpoint()); print(ollama.authoring_model()); print(ollama.embedding_model())')
    mapfile -t model_config_lines <<< "$model_config"
    export OLLAMA_HOST="${model_config_lines[0]}"
    case "${1:-list}" in
      list) ollama list ;;
      pull)
        ollama pull "${model_config_lines[1]}"
        ollama pull "${model_config_lines[2]}"
        ;;
      *) printf 'Usage: ./manage.sh models [pull]\n' >&2; exit 2 ;;
    esac
    ;;
  embeddings)
    require_env; need uv
    [[ ${1:-} == pull ]] || { printf 'Usage: ./manage.sh embeddings pull\n' >&2; exit 2; }
    api python -m antibocor.embeddings.provision
    ;;
  backup)
    require_env; need uv; need docker; need tar; need python3
    if (($# > 1)); then printf 'Usage: ./manage.sh backup [directory]\n' >&2; exit 2; fi
    api_port=${ANTIBOCOR_API_PORT:-8000}
    if [[ ! $api_port =~ ^[0-9]{1,5}$ ]] || ((10#$api_port < 1 || 10#$api_port > 65535)); then
      printf 'ANTIBOCOR_API_PORT must be a port number from 1 to 65535.\n' >&2; exit 2
    fi
    if python3 - "$api_port" <<'PYTHON'
import socket
import sys
with socket.socket() as sock:
    sock.settimeout(0.5)
    raise SystemExit(0 if sock.connect_ex(("127.0.0.1", int(sys.argv[1]))) == 0 else 1)
PYTHON
    then
      printf 'Port %s is occupied. Stop the API before taking a backup.\n' "$api_port" >&2; exit 1
    fi
    if command -v pgrep >/dev/null 2>&1 && pgrep -f '[u]vicorn.*antibocor[.]api[.]main:app' >/dev/null; then
      printf 'An AntiBocor API process is running. Stop it before taking a backup.\n' >&2; exit 1
    fi
    backup_parent=$(python3 -c 'import os,sys; print(os.path.realpath(sys.argv[1]))' "${1:-$ROOT/backups}")
    artifact_root=$(api python -c 'from antibocor.settings import artifact_dir; print(artifact_dir().resolve())')
    # Never archive the archive itself, even when the caller supplies a symlink.
    if [[ "$backup_parent/" == "$artifact_root/"* ]]; then
      printf 'The backup directory must be outside the artifact directory.\n' >&2; exit 2
    fi
    [[ -d $artifact_root ]] || { printf 'Artifact directory does not exist: %s\n' "$artifact_root" >&2; exit 1; }
    umask 077
    mkdir -p "$backup_parent"
    backup_tmp=$(mktemp -d "$backup_parent/.antibocor-backup.XXXXXXXX")
    backup_final="$backup_parent/antibocor-$(date -u +%Y%m%dT%H%M%SZ)-${backup_tmp##*.}"
    cleanup_backup() { [[ ! -d $backup_tmp ]] || rm -rf -- "$backup_tmp"; }
    trap cleanup_backup EXIT
    # The stopped API prevents resets from deleting files between the database
    # snapshot and artifact archive. Other writers must be stopped separately.
    "${COMPOSE[@]}" exec -T db sh -c 'exec pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' > "$backup_tmp/database.dump"
    tar -C "$artifact_root" -cf "$backup_tmp/artifacts.tar" .
    printf 'Created: %s\nDatabase: PostgreSQL custom-format dump\nArtifacts: content-addressed archive\n' "$(date -u +%FT%TZ)" > "$backup_tmp/README.txt"
    mv -- "$backup_tmp" "$backup_final"
    trap - EXIT
    printf 'Backup saved to %s\n' "$backup_final"
    ;;
  check)
    require_env; need uv; need pnpm
    api python -c 'from antibocor.api.main import app; print("API imports successfully:", app.title)'
    web typecheck
    web build
    ;;
  test)
    need pnpm; start_db
    api pytest -q -n auto --dist worksteal "$@"
    web test
    ;;
  e2e) need pnpm; start_db; web exec playwright test "$@" ;;
  browser-install) need pnpm; web exec playwright install chromium ;;
  eval)
    require_env; need uv
    case "${1:-}" in
      containment) script=containment.py ;;
      studio-gates) script=studio_gates.py ;;
      forensics) script=forensics.py ;;
      forensics-holdout) script=forensics_holdout.py ;;
      forensics-capture) script=forensics_capture.py ;;
      capture-kit) script=capture_kit.py ;;
      local-first) script=local_first.py ;;
      studio) script=studio.py ;;
      network-scale) script=network_scale.py ;;
      *) printf 'Usage: ./manage.sh eval {containment|studio-gates|forensics|forensics-holdout|forensics-capture|capture-kit|local-first|studio|network-scale} [args...]\n' >&2; exit 2 ;;
    esac
    shift
    # Commands run from apps/api; make explicit relative outputs relative to
    # the project root, where the caller invoked this management script.
    eval_args=("$@")
    for ((i = 0; i < ${#eval_args[@]}; i++)); do
      case ${eval_args[i]} in
        --output|--kit|--captures|--manifest|--out)
          if ((i + 1 >= ${#eval_args[@]})) || [[ ${eval_args[i+1]} == --* || -z ${eval_args[i+1]} ]]; then
            printf '%s\n' '--output requires a path.' >&2; exit 2
          fi
          ((i += 1))
          [[ ${eval_args[i]} == /* ]] || eval_args[i]="$ROOT/${eval_args[i]}"
          ;;
        --output=*)
          output=${eval_args[i]#--output=}
          [[ -n $output ]] || { printf '%s\n' '--output requires a path.' >&2; exit 2; }
          [[ $output == /* ]] || eval_args[i]="--output=$ROOT/$output"
          ;;
      esac
    done
    api python "$ROOT/evals/$script" "${eval_args[@]}"
    ;;
  reset)
    need uv; need python3
    api_port=${ANTIBOCOR_API_PORT:-8000}
    if [[ ! $api_port =~ ^[0-9]{1,5}$ ]] || ((10#$api_port < 1 || 10#$api_port > 65535)); then
      printf 'ANTIBOCOR_API_PORT must be a port number from 1 to 65535.\n' >&2
      exit 2
    fi
    # The API's write lock is process-local. A separate bootstrap process must
    # never reset its database while an API server may be using it.
    if python3 - "$api_port" <<'PYTHON'
import socket
import sys
port = int(sys.argv[1])
with socket.socket() as sock:
    sock.settimeout(0.5)
    raise SystemExit(0 if sock.connect_ex(("127.0.0.1", port)) == 0 else 1)
PYTHON
    then
      printf 'Port %s is occupied. Stop the API before resetting the database.\n' "$api_port" >&2
      exit 1
    fi
    if command -v pgrep >/dev/null 2>&1 && pgrep -f '[u]vicorn.*antibocor[.]api[.]main:app' >/dev/null; then
      printf 'An AntiBocor API process is running. Stop it before resetting the database.\n' >&2
      exit 1
    fi
    start_postgres
    printf 'Recreating the database; every scenario, paper, imported source and evidence record is deleted.\n'
    api python -m antibocor.bootstrap --recreate
    ;;
  clean)
    rm -rf -- .pytest_cache .hypothesis apps/api/.pytest_cache apps/api/.hypothesis apps/web/dist apps/web/.tanstack apps/web/node_modules/.vite apps/web/test-results apps/web/playwright-report
    printf 'Removed disposable build and test caches. Database, artifacts and dependencies are untouched.\n'
    ;;
  *) printf 'Unknown command: %s\n\n' "$command_name" >&2; usage >&2; exit 2 ;;
esac
