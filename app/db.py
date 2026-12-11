"""Database connection helpers (psycopg2, raw SQL only — no ORM, no SQLite).

One connection per request is kept in flask.g and closed when the request ends.
Rows come back as dicts (RealDictCursor) so templates can use row["column"].

Usage in a route:

    from app.db import cursor, transaction
    from app.members import queries as q

    # read-only
    with cursor() as cur:
        rows = q.list_penalties(cur, current_user.organization_id)

    # write (commits on success, rolls back on ANY exception, including RuleViolation)
    with transaction() as cur:
        q.create_penalty(cur, ...)

Query functions in <module>/queries.py always take a cursor as their first argument, so they
can be called from routes, from the seed script and from pytest without Flask.
"""
from contextlib import contextmanager

import psycopg2
import psycopg2.extras
from flask import current_app, g


def connect(dsn, timezone="Europe/Istanbul"):
    """Open a new connection. Used by the app, by sql/init_db.py, the seed script and tests."""
    return psycopg2.connect(
        dsn,
        cursor_factory=psycopg2.extras.RealDictCursor,
        options=f"-c timezone={timezone}",
    )


def get_db():
    """Return this request's connection, opening it on first use."""
    if "db" not in g:
        g.db = connect(current_app.config["DATABASE_URL"], current_app.config["DB_TIMEZONE"])
    return g.db


def close_db(_exc=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


@contextmanager
def cursor():
    """Cursor for read-only work. Ends the implicit transaction afterwards."""
    conn = get_db()
    cur = conn.cursor()
    try:
        yield cur
    finally:
        cur.close()
        conn.rollback()  # end the read transaction; nothing to commit


def _set_acting_user(cur):
    """Tell the database who is making this change (read by the certification_history trigger).

    set_config(..., true) is local to the transaction, so it never leaks into another request.
    """
    from flask_login import current_user

    if current_user and current_user.is_authenticated:
        cur.execute("SELECT set_config('app.user_id', %s, true)", (str(current_user.user_id),))


@contextmanager
def transaction():
    """Cursor for one write transaction: COMMIT on success, ROLLBACK on any exception."""
    conn = get_db()
    cur = conn.cursor()
    try:
        _set_acting_user(cur)
        yield cur
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()


@contextmanager
def savepoint(cur, name="sp"):
    """Run one statement whose constraint error the caller wants to turn into a RuleViolation.

    A failed statement aborts the whole PostgreSQL transaction ("current transaction is aborted").
    Wrapping it in a SAVEPOINT lets the caller catch e.g. UniqueViolation, roll back only that
    statement and keep using the cursor (important in tests and multi-step transactions):

        with savepoint(cur):
            cur.execute("INSERT ...")
    The savepoint is not released on success, so the caller can still fetchone() the result of
    the statement after the block; it disappears at COMMIT / ROLLBACK of the transaction.
    """
    cur.execute(f"SAVEPOINT {name}")  # constant identifier, never user input
    try:
        yield
    except Exception:
        cur.execute(f"ROLLBACK TO SAVEPOINT {name}")
        raise


def init_app(app):
    app.teardown_appcontext(close_db)
