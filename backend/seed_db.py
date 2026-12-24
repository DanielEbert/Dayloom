import argparse

from app import HERE, app, connection, init_db


def seed_db(seed):
    init_db()
    with app.app_context(), connection() as db:
        db.execute("BEGIN IMMEDIATE")
        if db.execute("SELECT 1 FROM entries LIMIT 1").fetchone():
            return False
        seed(db)
        return True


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
    print(f"Seeded {app.config['DATABASE']}")
