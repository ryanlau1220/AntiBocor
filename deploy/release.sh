#!/usr/bin/env bash
# Release and roll back the production stack. Run on the server from the repository root.
#   POSTGRES_PASSWORD=... deploy/release.sh release   back up data, keep the running images as :previous, build and start
#   POSTGRES_PASSWORD=... deploy/release.sh rollback  restart the images kept as :previous
# Rolling back restores code only. Migrations run forward on start, so if a release changed the schema, restore the backup it printed too.
set -Eeuo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
COMPOSE=(docker compose -f compose.deploy.yaml)
IMAGES=(antibocor-deploy-api antibocor-deploy-web)
case "${1:-}" in
  release)
    mkdir -p backups
    backup="backups/antibocor-$(date +%Y%m%d-%H%M%S).sql.gz"
    "${COMPOSE[@]}" exec -T db pg_dump -U antibocor antibocor | gzip > "$backup"
    printf 'Database backup: %s\n' "$backup"
    for image in "${IMAGES[@]}"; do
      docker image inspect "$image:latest" >/dev/null 2>&1 && docker tag "$image:latest" "$image:previous"
    done
    "${COMPOSE[@]}" up -d --build --wait
    ;;
  rollback)
    for image in "${IMAGES[@]}"; do docker tag "$image:previous" "$image:latest"; done
    "${COMPOSE[@]}" up -d --no-build --force-recreate api web
    ;;
  *) printf 'Usage: %s release|rollback\n' "$0" >&2; exit 2 ;;
esac
