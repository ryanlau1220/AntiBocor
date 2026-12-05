"""Prepare an existing deployment without clearing its data."""
from antibocor.api import state
from antibocor.persistence import db, repository


def main() -> None:
    db.create_database()
    db.migrate()
    with db.lock, db.Session() as session:
        if not repository.scenarios(session):
            state.seed_database(session)
            session.commit()


if __name__ == "__main__":
    main()
