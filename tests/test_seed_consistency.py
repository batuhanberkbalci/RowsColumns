"""Runs the full seed into the test database and checks the data obeys the business rules.

Evidence for M3 report section 4.3 (data consistency). Every owner should add the checks for
their own tables here when they grow their seed module.
"""
import pytest

from sql import init_db


@pytest.fixture
def seeded(conn):
    init_db.seed_all(conn, verbose=False)
    return conn


def scalar(cur, sql):
    cur.execute(sql)
    return list(cur.fetchone().values())[0]


def test_every_table_has_rows(seeded, cur):
    from app.main.queries import TABLES

    for t in TABLES:
        assert scalar(cur, f"SELECT COUNT(*) FROM {t}") > 0, t


def test_one_default_tier_per_org(seeded, cur):
    assert scalar(cur, """SELECT COUNT(*) FROM organizations o WHERE
                          (SELECT COUNT(*) FROM membership_tiers t WHERE t.organization_id = o.organization_id AND t.is_default) <> 1""") == 0


def test_no_overlapping_active_reservations(seeded, cur):
    assert scalar(cur, """
        SELECT COUNT(*) FROM reservations a JOIN reservations b
          ON a.equipment_id = b.equipment_id AND a.reservation_id < b.reservation_id
         AND a.start_time < b.end_time AND a.end_time > b.start_time
        WHERE a.status IN ('booked','checked_in') AND b.status IN ('booked','checked_in')""") == 0


def test_no_reservation_inside_maintenance(seeded, cur):
    assert scalar(cur, """
        SELECT COUNT(*) FROM reservations r JOIN maintenance_records m ON m.equipment_id = r.equipment_id
        WHERE m.status IN ('planned','in_progress') AND r.status NOT IN ('cancelled')
          AND r.start_time < m.planned_end AND r.end_time > m.planned_start""") == 0


def test_sessions_only_for_started_reservations(seeded, cur):
    assert scalar(cur, """
        SELECT COUNT(*) FROM usage_sessions s JOIN reservations r ON r.reservation_id = s.reservation_id
        WHERE r.status NOT IN ('completed','checked_in') OR s.checked_in_at > NOW()""") == 0


# ---------------- Batuhan: user_certifications, penalties ----------------

def test_certificates_same_org_and_training_required(seeded, cur):
    assert scalar(cur, """
        SELECT COUNT(*) FROM user_certifications uc
        JOIN users u ON u.user_id = uc.user_id
        JOIN equipment_categories c ON c.category_id = uc.category_id
        WHERE u.organization_id <> c.organization_id OR NOT c.requires_training OR u.role <> 'member'""") == 0


def test_past_training_bookings_had_a_certificate(seeded, cur):
    # Every completed booking of training equipment was made by a member whose certificate was
    # granted before the booking. The only exceptions are the deliberately removed certificates
    # of the Q-06 'missing' scenario, which always have an upcoming booking.
    assert scalar(cur, """
        SELECT COUNT(*) FROM reservations r
        JOIN equipment e ON e.equipment_id = r.equipment_id
        JOIN equipment_categories c ON c.category_id = e.category_id
        LEFT JOIN user_certifications uc ON uc.user_id = r.user_id AND uc.category_id = c.category_id
        WHERE c.requires_training AND r.status = 'completed'
          AND (uc.user_id IS NULL OR uc.granted_at > r.created_at::date)
          AND NOT (uc.user_id IS NULL AND EXISTS (
                SELECT 1 FROM reservations r2 JOIN equipment e2 ON e2.equipment_id = r2.equipment_id
                WHERE r2.user_id = r.user_id AND e2.category_id = c.category_id
                  AND r2.status = 'booked' AND r2.start_time > NOW()))""") == 0


def test_penalties_consistent(seeded, cur):
    assert scalar(cur, """
        SELECT COUNT(*) FROM penalties p
        LEFT JOIN reservations r ON r.reservation_id = p.reservation_id
        JOIN users u ON u.user_id = p.user_id
        LEFT JOIN users i ON i.user_id = p.issued_by
        WHERE (r.reservation_id IS NOT NULL AND r.user_id <> p.user_id)
           OR (i.user_id IS NOT NULL AND i.organization_id <> u.organization_id)
           OR i.role = 'member' OR u.role <> 'member' OR p.issued_at > NOW()""") == 0
    assert scalar(cur, """SELECT COUNT(*) FROM penalties p JOIN reservations r ON r.reservation_id = p.reservation_id
                          WHERE p.reason = 'no_show' AND r.status <> 'no_show'""") == 0


def test_q06_has_examples_in_every_org_with_training_bookings(seeded, cur):
    from app.members import queries as q

    cur.execute("SELECT organization_id FROM organizations")
    orgs = [r["organization_id"] for r in cur.fetchall()]
    risks = {r["risk"] for o in orgs for r in q.certification_risk(cur, o)}
    assert risks == {"missing", "revoked", "expires_before_end"}
