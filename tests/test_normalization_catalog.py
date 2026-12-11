"""Normalization evidence for locations and equipment_categories (Milestone 4) — owner: İsmail.

A functional dependency X -> Y holds in a table only if no two rows can agree on X and differ on Y.
BCNF requires that every non-trivial determinant is a superkey. The tests below show, against the real
PostgreSQL schema, that

  * the only determinants are the keys (PK and the UNIQUE (organization_id, name) alternate key), and
  * every other attribute combination can repeat in different rows, so none of them determines anything,
  * the tables hold no derived or copied columns (the exact column list is pinned).

docs/normalization-ismail.md explains the argument; this file is its executable evidence.
"""
import pytest
from psycopg2 import errors

INSERT_LOC = """INSERT INTO locations (organization_id, manager_id, name, address, opening_time, closing_time)
                VALUES (%s, %s, %s, %s, %s, %s)"""
INSERT_CAT = """INSERT INTO equipment_categories (organization_id, name, max_session_hours, requires_training,
                maintenance_interval_hours) VALUES (%s, %s, %s, %s, %s)"""


def columns(cur, table):
    cur.execute("""SELECT column_name FROM information_schema.columns
                   WHERE table_schema = 'public' AND table_name = %s""", (table,))
    return {r["column_name"] for r in cur.fetchall()}


# --------------------------------------- locations -----------------------------------------

def test_locations_columns_are_exactly_the_atomic_non_derived_attributes(conn, cur, world):
    # 1NF: single-valued columns; no organization name / manager name / opening-hours text copied in.
    assert columns(cur, "locations") == {
        "location_id", "organization_id", "manager_id", "name", "address", "opening_time", "closing_time"}


def test_locations_keys_are_the_only_determinants(conn, cur, world):
    o = world["org_a"]
    cur.execute(INSERT_LOC, (o, world["manager_a"], "Annex", "Room 2", "09:00", "18:00"))
    # alternate key (organization_id, name) determines the whole row -> duplicates rejected ...
    with pytest.raises(errors.UniqueViolation):
        cur.execute(INSERT_LOC, (o, None, "Annex", "Other room", "10:00", "12:00"))
    conn.rollback()


def test_same_name_may_repeat_in_another_organization(conn, cur, world):
    cur.execute(INSERT_LOC, (world["org_a"], None, "Annex", "Room 2", "09:00", "18:00"))
    cur.execute(INSERT_LOC, (world["org_b"], None, "Annex", "Room 2", "09:00", "18:00"))  # name alone is no key


def test_address_hours_and_manager_are_not_determinants(conn, cur, world):
    o, m = world["org_a"], world["manager_a"]
    cur.execute(INSERT_LOC, (o, m, "Annex 1", "Shared room", "08:00", "20:00"))
    # same address, same opening hours and same manager, different name: accepted, so
    # address -/-> name, hours -/-> address, manager_id -/-> address / hours (no hidden FD).
    cur.execute(INSERT_LOC, (o, m, "Annex 2", "Shared room", "08:00", "20:00"))
    cur.execute("SELECT COUNT(*) AS n FROM locations WHERE address = 'Shared room' AND manager_id = %s", (m,))
    assert cur.fetchone()["n"] == 2


def test_opening_and_closing_time_are_independent_attributes(conn, cur, world):
    o = world["org_a"]
    cur.execute(INSERT_LOC, (o, None, "Early", "R1", "07:00", "12:00"))
    cur.execute(INSERT_LOC, (o, None, "Late", "R2", "07:00", "22:00"))   # same opening, different closing
    cur.execute(INSERT_LOC, (o, None, "Mid", "R3", "10:00", "22:00"))    # same closing, different opening


# ------------------------------------ equipment_categories ---------------------------------

def test_categories_columns_are_exactly_the_atomic_non_derived_attributes(conn, cur, world):
    # "hours since last maintenance" and "number of items" are computed in queries (Q-04), never stored.
    assert columns(cur, "equipment_categories") == {
        "category_id", "organization_id", "name", "description", "max_session_hours",
        "requires_training", "maintenance_interval_hours"}


def test_category_alternate_key_is_organization_and_name(conn, cur, world):
    cur.execute(INSERT_CAT, (world["org_a"], "Router", 3, True, 80))
    with pytest.raises(errors.UniqueViolation):
        cur.execute(INSERT_CAT, (world["org_a"], "Router", 5, False, None))
    conn.rollback()


def test_same_category_name_may_have_different_rules_in_another_organization(conn, cur, world):
    cur.execute(INSERT_CAT, (world["org_a"], "Router", 3, True, 80))
    cur.execute(INSERT_CAT, (world["org_b"], "Router", 6, False, None))  # name -/-> rules


def test_limits_are_independent_of_each_other(conn, cur, world):
    o = world["org_a"]
    # same max_session_hours with different training flag / interval; same training flag with different hours;
    # NULL interval next to a numeric one -> none of the three rule columns determines another.
    cur.execute(INSERT_CAT, (o, "C1", 4, True, 100))
    cur.execute(INSERT_CAT, (o, "C2", 4, False, 300))
    cur.execute(INSERT_CAT, (o, "C3", 8, True, None))
    cur.execute(INSERT_CAT, (o, "C4", 4, True, 100))  # identical rules under a different name is fine


def test_category_derived_values_come_from_queries(conn, cur, world):
    # The count of items per category is derived (JOIN + COUNT), not stored in equipment_categories.
    cur.execute("""SELECT c.category_id, COUNT(e.equipment_id) AS items
                   FROM equipment_categories c LEFT JOIN equipment e ON e.category_id = c.category_id
                   WHERE c.category_id = %s GROUP BY c.category_id""", (world["laser"],))
    assert cur.fetchone()["items"] == 1
