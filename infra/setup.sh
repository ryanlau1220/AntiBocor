#!/bin/sh
# Start PostgreSQL, apply the migrations and seed the synthetic scenario.
set -eu
cd "$(dirname "$0")/.."
docker compose -f infra/compose.yaml up -d --wait
cd apps/api
uv run python -m antibocor.bootstrap "$@"
