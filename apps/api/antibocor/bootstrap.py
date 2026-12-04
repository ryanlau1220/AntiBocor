"""Create the configured database if needed, apply the migrations, delete every record and seed the quick synthetic scenario. Run from apps/api: uv run python -m antibocor.bootstrap [--recreate]"""
import argparse

from antibocor.api import state
from antibocor.persistence import db


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m antibocor.bootstrap", description=__doc__)
    parser.add_argument("--recreate", action="store_true", help="drop the configured database first; every record in it is lost")
    args = parser.parse_args()
    db.create_database(recreate=args.recreate)
    db.migrate()
    with db.lock, db.Session() as session:
        state.reset_database(session)
    print(f"Database {db.engine.url.database} is at revision {db.head()} and holds the seeded quick scenario")


if __name__ == "__main__":
    main()
