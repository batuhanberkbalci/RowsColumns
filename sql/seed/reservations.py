"""Seed: reservations, usage_sessions — owner: Malek Al Soufi.

Milestone 2 targets (Section 7): ~1,000 reservations, ~700 usage sessions — 8 weeks of history and
2 weeks ahead, up to two bookings per item per day (morning / afternoon half of the opening hours).
It respects: no overlaps, no booking inside maintenance periods, opening
hours, category max_session_hours, tier limits (active bookings, weekly hours, advance days),
and sessions only for reservations that started.
Reservation status and usage_sessions always agree (trg_reservation_session_consistency):
checked_in <-> open session, completed <-> closed session, every other status -> no session.

Certificates for training-required bookings get their final dates from sql/seed/members.py
(Batuhan), which dates each booking member's certificate before their first booking. Future bookings
of training equipment need the certificate already at INSERT time (trg_reservation_rules), so a
provisional one is inserted just before such a booking.
"""
from collections import defaultdict
from datetime import datetime, time, timedelta

DAYS_BACK, DAYS_AHEAD = 56, 13
BOOKING_CHANCE = 0.14  # per item, per day, per half-day slot


def seed(cur, ctx):
    rng, now = ctx.rng, ctx.now
    today = now.date()
    counts = {"reservations": 0, "usage_sessions": 0}

    cur.execute("SELECT organization_id FROM organizations ORDER BY organization_id")
    for org in cur.fetchall():
        org_id = org["organization_id"]
        cur.execute(
            """
            SELECT u.user_id, t.max_active_reservations, t.max_hours_per_week, t.max_advance_days
            FROM users u JOIN membership_tiers t ON t.tier_id = u.tier_id
            WHERE u.organization_id = %s AND u.role = 'member' AND u.status = 'approved' AND u.is_active
            ORDER BY u.user_id
            """,
            (org_id,),
        )
        members = cur.fetchall()
        cur.execute(
            """
            SELECT e.equipment_id, e.status, c.max_session_hours, c.category_id, c.requires_training,
                   l.opening_time, l.closing_time, l.manager_id
            FROM equipment e
            JOIN equipment_categories c ON c.category_id = e.category_id
            JOIN locations l            ON l.location_id = e.location_id
            WHERE l.organization_id = %s AND e.status <> 'retired'
            ORDER BY e.equipment_id
            """,
            (org_id,),
        )
        items = cur.fetchall()
        cur.execute(
            """
            SELECT m.equipment_id, m.planned_start, m.planned_end
            FROM maintenance_records m
            JOIN equipment e ON e.equipment_id = m.equipment_id
            JOIN locations l ON l.location_id = e.location_id
            WHERE l.organization_id = %s AND m.status <> 'cancelled'
            """,
            (org_id,),
        )
        maintenance = defaultdict(list)
        for m in cur.fetchall():
            maintenance[m["equipment_id"]].append((m["planned_start"], m["planned_end"]))

        active = defaultdict(int)       # user -> active upcoming bookings
        week_hours = defaultdict(int)   # (user, iso year, iso week) -> booked hours

        for item in items:
            # whole hours inside opening time (an 08:30 opening -> first slot 09:00); the day is split
            # into a morning and an afternoon half so two bookings of one item never overlap
            open_h = item["opening_time"].hour + (1 if item["opening_time"].minute else 0)
            close_h = item["closing_time"].hour
            mid_h = (open_h + close_h) // 2
            for d, half in ((d, h) for d in range(-DAYS_BACK, DAYS_AHEAD + 1) for h in (0, 1)):
                if item["status"] == "out_of_service" and d >= 0:
                    continue
                if rng.random() > BOOKING_CHANCE:
                    continue
                day = today + timedelta(days=d)
                lo, hi = (open_h, mid_h) if half == 0 else (mid_h, close_h)
                duration = rng.randint(1, min(3, item["max_session_hours"], hi - lo))
                start = datetime.combine(day, time(rng.randint(lo, hi - duration)))
                end = start + timedelta(hours=duration)
                if any(s < end and e > start for s, e in maintenance[item["equipment_id"]]):
                    continue  # BR-4

                upcoming = end > now
                created_at = (now - timedelta(hours=rng.randint(1, 24))) if upcoming else \
                    start - timedelta(days=rng.randint(1, 6), hours=rng.randint(0, 8))
                week = tuple(start.isocalendar())[:2]
                candidates = members[:]
                rng.shuffle(candidates)
                chosen = None
                for m in candidates:
                    if upcoming and active[m["user_id"]] >= m["max_active_reservations"]:
                        continue
                    if (start.date() - created_at.date()).days > m["max_advance_days"]:
                        continue
                    if week_hours[(m["user_id"], *week)] + duration > m["max_hours_per_week"]:
                        continue
                    chosen = m
                    break
                if chosen is None:
                    continue

                if end <= now:
                    r = rng.random()
                    status = "cancelled" if r < 0.08 else "no_show" if r < 0.20 else "completed"
                elif start <= now:
                    status = "checked_in"
                else:
                    status = "cancelled" if rng.random() < 0.05 else "booked"
                if status in ("booked", "checked_in"):
                    active[chosen["user_id"]] += 1
                if status != "cancelled":
                    week_hours[(chosen["user_id"], *week)] += duration

                if status == "booked" and item["requires_training"]:
                    # trg_reservation_rules only accepts a future booking of training equipment from a
                    # certified member. Provisional certificate; sql/seed/members.py sets its final dates.
                    cur.execute(
                        """
                        INSERT INTO user_certifications (user_id, category_id, granted_at, expires_at, status)
                        VALUES (%s, %s, %s, NULL, 'active')
                        ON CONFLICT (user_id, category_id) DO NOTHING
                        """,
                        (chosen["user_id"], item["category_id"], today - timedelta(days=30)),
                    )
                cur.execute(
                    """
                    INSERT INTO reservations (user_id, equipment_id, start_time, end_time, status, purpose, created_at)
                    VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING reservation_id
                    """,
                    (chosen["user_id"], item["equipment_id"], start, end, status,
                     rng.choice(["Course project", "Thesis work", "Prototype", "Client shoot", "Practice", None]),
                     created_at),
                )
                reservation_id = cur.fetchone()["reservation_id"]
                counts["reservations"] += 1

                if status in ("completed", "checked_in"):
                    checked_in = min(start + timedelta(minutes=rng.randint(0, 10)), now)  # never in the future
                    checked_out, condition, notes = None, None, None
                    if status == "completed":
                        if rng.random() < 0.15:  # late return
                            checked_out = end + timedelta(minutes=rng.randint(20, 60))
                        else:
                            checked_out = end - timedelta(minutes=rng.randint(0, 15))
                        checked_out = min(checked_out, now)  # a late return cannot end after "now"
                        r = rng.random()
                        condition = "damaged" if r < 0.05 else "minor_issue" if r < 0.15 else "good"
                        notes = {"damaged": "Visible damage reported at return.",
                                 "minor_issue": "Minor issue noted."}.get(condition)
                    cur.execute(
                        """
                        INSERT INTO usage_sessions (reservation_id, checked_in_by, checked_in_at,
                                                    checked_out_at, return_condition, notes)
                        VALUES (%s, %s, %s, %s, %s, %s)
                        """,
                        (reservation_id, item["manager_id"], checked_in, checked_out, condition, notes),
                    )
                    counts["usage_sessions"] += 1
    return counts
