# Operations

AntiBocor currently assumes one API process and one active workspace. Its write lock is local to that process; do not run multiple API workers against the same database. The application does not authenticate users. Keep the API and database on localhost and use only synthetic or authorized public material. A publicly accessible or shared deployment needs an authenticated access layer and a concurrency design before real examination data can be used.

## Backup

Stop all API processes and any other database or artifact writers first. Then run `./manage.sh backup` or `./manage.sh backup /path/outside/artifacts`. The destination receives a private directory containing `database.dump` in PostgreSQL custom format and `artifacts.tar` with the complete artifact directory, including generated papers, evidence and local model files. Choose a destination with enough free space. The command refuses to place the backup inside the artifact directory and removes incomplete backups after an error. Keep the resulting directory in protected storage: it contains all local data.

The command checks the configured API port and searches for local Uvicorn processes, but it cannot detect remote writers, other server implementations or another host sharing the database or artifact directory. Stop those separately. Do not delete or modify the source database or artifact directory during the backup.

## Restore to a separate workspace

Restore into a new database and an empty artifact directory, keeping the existing workspace untouched until the restore is reviewed. These commands assume the Compose database is running and `BACKUP_DIR` names the saved directory:

```sh
docker compose exec -T db sh -c 'createdb -U "$POSTGRES_USER" antibocor_restore'
docker compose exec -T db sh -c 'pg_restore -U "$POSTGRES_USER" -d antibocor_restore --exit-on-error' < "$BACKUP_DIR/database.dump"
mkdir -p /path/to/empty-artifacts
tar --no-same-owner -xf "$BACKUP_DIR/artifacts.tar" -C /path/to/empty-artifacts
```

Choose a new database name if `antibocor_restore` exists. The restore does not change `.env`, activate the restored database, or overwrite the current artifacts. After reviewing the restored state on an isolated instance, configure `POSTGRES_DB` and `ARTIFACT_DIR` for that instance. Database revision compatibility, filesystem ownership, model availability and recovery from backup must be verified for the intended host before relying on it.
