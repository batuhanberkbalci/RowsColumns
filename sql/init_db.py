"""Create (and optionally reset / seed) the database using raw SQL files.

Run from the repository root:

    python sql/init_db.py                  # create tables (fails if they already exist)
    python sql/init_db.py --reset          # drop all tables, then create them
    python sql/init_db.py --reset --seed   # drop, create, insert sample data  <- usual command
    python sql/init_db.py --seed-only      # insert sample data into existing empty tables

Uses DATABASE_URL from .env unless --database-url is given.
"""
import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.db import connect  # noqa: E402
from config import Config  # noqa: E402

SQL_DIR = ROOT / "sql"
SCHEMA_DIR = SQL_DIR / "schema"


def schema_files():
    """sql/schema/NN_table.sql files in numeric (= FK dependency) order."""
    return sorted(SCHEMA_DIR.glob("[0-9][0-9]_*.sql"))


def run_sql_file(cur, path):
    cur.execute(Path(path).read_text(encoding="utf-8"))


def drop_all(conn):
    with conn.cursor() as cur:
        run_sql_file(cur, SQL_DIR / "drop.sql")
    conn.commit()


def create_all(conn, verbose=True):
    with conn.cursor() as cur:
        for path in schema_files():
            if verbose:
                print(f"  creating  {path.name}")
            run_sql_file(cur, path)
    conn.commit()


def seed_all(conn, verbose=True):
    from sql.seed import run_all

    run_all(conn, verbose=verbose)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("--reset", action="store_true", help="drop all tables first")
    parser.add_argument("--seed", action="store_true", help="insert sample data after creating")
    parser.add_argument("--seed-only", action="store_true", help="only insert sample data")
    parser.add_argument("--database-url", default=os.environ.get("DATABASE_URL", Config.DATABASE_URL))
    args = parser.parse_args(argv)

    conn = connect(args.database_url)
    try:
        if not args.seed_only:
            if args.reset:
                print("Dropping tables ...")
                drop_all(conn)
            print("Creating tables ...")
            create_all(conn)
        if args.seed or args.seed_only:
            print("Seeding ...")
            seed_all(conn)
        print("Done.")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
