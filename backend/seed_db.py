import argparse

from sqlalchemy import select

from database import DATABASE, HERE, Entry, init_db, make_engine, write_session


def seed_db(seed, database=DATABASE):
    engine = make_engine(database)
    try:
        init_db(engine)
        with write_session(engine) as db:
            if db.scalar(select(Entry.id).limit(1)) is not None:
                return False
            seed(db)
            return True
    finally:
        engine.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Seed an empty diary.")
    parser.add_argument("--private", action="store_true", help="Use local seed.py instead of dummy data")
    args = parser.parse_args()
    if args.private:
        if not (HERE / "seed.py").is_file():
            parser.error("Private seeding requires backend/seed.py.")
        from seed import seed
    else:
        from dummy_seeds import seed

    if not seed_db(seed):
        raise SystemExit("Diary already contains entries. Nothing was added.")
    print(f"Seeded {DATABASE}")
