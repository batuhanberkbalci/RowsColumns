"""One psycopg2 connection per request. Raw SQL only, no ORM."""
import psycopg2
import psycopg2.extras
import glob
import os
import click
from flask import current_app, g



def get_db():
    if "db" not in g:
        g.db = psycopg2.connect(
            current_app.config["DATABASE_URL"],
            cursor_factory=psycopg2.extras.RealDictCursor,
        )
    return g.db


def close_db(exc=None):
    db = g.pop("db", None)
    if db is not None:
        if exc is not None:
            db.rollback()
        db.close()

def init_app(app):
    app.teardown_appcontext(close_db)
    app.cli.add_command(init_db_command)
    from .seed import seed_command
    app.cli.add_command(seed_command)

def run_sql_dir(path):
    db = get_db()
    with db.cursor() as cur:
        for f in sorted(glob.glob(os.path.join(path, "*.sql"))):
            with open(f, encoding="utf-8") as fh:
                cur.execute(fh.read())
    db.commit()


@click.command("init-db")
@click.option("--dev", is_flag=True, help="Load temporary stub tables first.")
def init_db_command(dev):
    if dev:
        run_sql_dir("sql/dev")
    run_sql_dir("sql/schema")
    click.echo("Database initialized.")