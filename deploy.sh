#!/usr/bin/env bash
# Run from this checkout: ./deploy.sh release|rollback|status
set -Eeuo pipefail

TARGET=${DEPLOY_TARGET:-oracle}

remote_release() {
  local stage=$1 root="$HOME/AntiBocor" api_id web_id api_container web_container backup_tmp backup stamp state_tmp stopped=0 replacing=0
  cd "$root"
  local -a compose=(docker compose --env-file "$root/.env" -f "$root/compose.deploy.yaml")
  mkdir -p .release-state backups
  exec 9>.release-state/lock
  flock -n 9 || { echo 'Another release is running.' >&2; return 1; }
  [[ -f .env ]] || { echo 'The server deployment .env is missing.' >&2; return 1; }
  api_container=$("${compose[@]}" ps -q api)
  [[ -n $api_container ]] || { echo 'The existing API is not running; refusing to replace it without a backup.' >&2; return 1; }
  web_container=$("${compose[@]}" ps -q web)
  [[ -n $web_container ]] || { echo 'The existing web container is not running.' >&2; return 1; }
  # Preserve the running images before building replaces the latest image tags.
  api_id=$(docker inspect --format '{{.Image}}' "$api_container")
  web_id=$(docker inspect --format '{{.Image}}' "$web_container")
  docker tag "$api_id" antibocor-deploy-api:previous
  docker tag "$web_id" antibocor-deploy-web:previous
  state_tmp=$(mktemp -d "$root/.release-state/previous.XXXXXXXX")
  mkdir "$state_tmp/deploy"
  cp compose.deploy.yaml "$state_tmp/compose.deploy.yaml"
  cp deploy/nginx.conf "$state_tmp/deploy/nginx.conf"

  # Only replace application source, not the server's .env, backups or data volumes.
  rsync -a --delete "$stage/apps/api/antibocor/" apps/api/antibocor/
  rsync -a --delete "$stage/apps/web/src/" apps/web/src/
  rsync -a --delete "$stage/apps/web/public/" apps/web/public/
  cp "$stage/apps/api/"{alembic.ini,pyproject.toml,uv.lock} apps/api/
  cp "$stage/apps/web/"{package.json,pnpm-lock.yaml,pnpm-workspace.yaml,vite.config.ts,tsconfig.json} apps/web/
  cp "$stage/compose.deploy.yaml" "$stage/.dockerignore" .
  cp "$stage/deploy/"{api.Dockerfile,web.Dockerfile,nginx.conf} deploy/
  cp "$stage/deploy.sh" .
  "${compose[@]}" config -q
  "${compose[@]}" build api web
  ln -sfn "${state_tmp##*/}" .release-state/previous

  umask 077
  backup_tmp=$(mktemp -d "$root/backups/.incomplete.XXXXXXXX")
  cleanup() {
    local status=$?
    if (( status != 0 )); then
      [[ ! -d $backup_tmp ]] || rm -rf -- "$backup_tmp"
      if (( stopped && ! replacing )); then
        echo 'Release stopped before replacing the API; restarting the original container.' >&2
        docker start "$api_container" >/dev/null || true
      elif (( replacing )); then
        echo 'Release did not finish. The backup is retained; inspect the services before rollback.' >&2
      fi
    fi
  }
  trap cleanup EXIT
  "${compose[@]}" stop api
  stopped=1
  "${compose[@]}" exec -T db pg_dump -U antibocor -d antibocor -Fc > "$backup_tmp/database.dump"
  docker run --rm --entrypoint tar -v antibocor-deploy_artifacts:/data:ro antibocor-deploy-api:previous -C /data -cf - . | gzip > "$backup_tmp/artifacts.tar.gz"
  [[ -s $backup_tmp/database.dump && -s $backup_tmp/artifacts.tar.gz ]]
  stamp=$(date -u +%Y%m%dT%H%M%SZ)
  backup="$root/backups/antibocor-$stamp-${backup_tmp##*.}"
  mv "$backup_tmp" "$backup"
  printf 'Backup: %s\n' "$backup"
  replacing=1
  "${compose[@]}" up -d --no-build --wait --wait-timeout 180
  check_health
  check_public
  trap - EXIT
  echo 'Release is running.'
}

check_health() {
  local attempt
  for ((attempt = 0; attempt < 60; attempt++)); do
    if curl --noproxy '*' -fsS --max-time 5 http://127.0.0.1:18080/api/health | python3 -c 'import json,sys; d=json.load(sys.stdin); sys.exit(0 if d.get("status") == "ok" and d.get("database", {}).get("migrated") else 1)' 2>/dev/null &&
       curl --noproxy '*' -fsS -o /dev/null --max-time 5 http://127.0.0.1:13081/ &&
       curl --noproxy '*' -fsS -o /dev/null --max-time 5 http://172.18.0.1:13080/api/health; then
      return 0
    fi
    sleep 2
  done
  echo 'Application health check failed.' >&2
  return 1
}

check_public() {
  local path
  for path in / /api/health /docs /openapi.json; do
    curl --noproxy '*' -fsS -o /dev/null --retry 5 --retry-all-errors --retry-delay 2 --connect-timeout 5 --max-time 30 "https://antibocor.duckdns.org$path"
    printf 'OK https://antibocor.duckdns.org%s\n' "$path"
  done
}

remote_rollback() {
  local root="$HOME/AntiBocor" previous current_revision previous_revision
  cd "$root"
  mkdir -p .release-state
  exec 9>.release-state/lock
  flock -n 9 || { echo 'Another release is running.' >&2; return 1; }
  previous=$(readlink -f .release-state/previous || true)
  [[ -f $previous/compose.deploy.yaml && -f $previous/deploy/nginx.conf ]] || { echo 'No previous release is recorded.' >&2; return 1; }
  docker image inspect antibocor-deploy-api:previous antibocor-deploy-web:previous >/dev/null
  local -a current=(docker compose --env-file "$root/.env" -f "$root/compose.deploy.yaml")
  current_revision=$("${current[@]}" exec -T db psql -U antibocor -d antibocor -Atc 'SELECT version_num FROM alembic_version')
  previous_revision=$(docker run --rm --entrypoint /app/apps/api/.venv/bin/alembic antibocor-deploy-api:previous -c /app/apps/api/alembic.ini heads | awk '{print $1}')
  [[ -n $current_revision && $current_revision == "$previous_revision" ]] || { echo 'Rollback refused: the previous API does not match the current database revision. Restore the matching backup separately.' >&2; return 1; }
  docker tag antibocor-deploy-api:previous antibocor-deploy-api:latest
  docker tag antibocor-deploy-web:previous antibocor-deploy-web:latest
  cp "$previous/compose.deploy.yaml" "$root/compose.deploy.yaml"
  cp "$previous/deploy/nginx.conf" "$root/deploy/nginx.conf"
  "${current[@]}" up -d --no-build --force-recreate --no-deps api web gateway
  check_health
  check_public
  echo 'Previous images are running. Database and artifacts were not reverted.'
}

case "${1:-}" in
  release)
    [[ $# == 1 ]] || { echo 'Usage: ./deploy.sh release|rollback|status' >&2; exit 2; }
    ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
    archive=$(mktemp "${TMPDIR:-/tmp}/antibocor-release.XXXXXXXX.tar.gz")
    stage=''
    cleanup_local() {
      rm -f "$archive"
      if [[ -n $stage ]]; then
        # The staging path has been validated locally.
        # shellcheck disable=SC2029
        ssh "$TARGET" "rm -rf -- '$stage'" >/dev/null 2>&1 || true
      fi
    }
    trap cleanup_local EXIT
    tar -C "$ROOT" -czf "$archive" --exclude='__pycache__' --exclude='*.pyc' \
      apps/api/antibocor apps/api/alembic.ini apps/api/pyproject.toml apps/api/uv.lock \
      apps/web/src apps/web/public apps/web/package.json apps/web/pnpm-lock.yaml apps/web/pnpm-workspace.yaml \
      apps/web/vite.config.ts apps/web/tsconfig.json compose.deploy.yaml deploy deploy.sh .dockerignore
    stage=$(ssh "$TARGET" 'mkdir -p "$HOME/AntiBocor/.release-staging"; mktemp -d "$HOME/AntiBocor/.release-staging/stage.XXXXXXXX"')
    if [[ ! $stage =~ ^/home/ubuntu/AntiBocor/\.release-staging/stage\.[a-zA-Z0-9]+$ ]]; then
      stage=''
      echo 'Unexpected staging path from server.' >&2
      exit 1
    fi
    # The staging path is validated above and must expand on the local side.
    # shellcheck disable=SC2029
    ssh "$TARGET" "tar -xzf - -C '$stage'" < "$archive"
    # shellcheck disable=SC2029
    ssh "$TARGET" "trap 'rm -rf -- \"$stage\"' EXIT; bash '$stage/deploy.sh' --apply '$stage'"
    ;;
  rollback|status)
    [[ $# == 1 ]] || { echo 'Usage: ./deploy.sh release|rollback|status' >&2; exit 2; }
    # shellcheck disable=SC2029
    ssh "$TARGET" "bash -s -- --$1" < "${BASH_SOURCE[0]}"
    ;;
  --apply) remote_release "$2" ;;
  --rollback) remote_rollback ;;
  --status)
    cd "$HOME/AntiBocor"
    docker compose --env-file .env -f compose.deploy.yaml ps
    ;;
  *) echo 'Usage: ./deploy.sh release|rollback|status' >&2; exit 2 ;;
esac
