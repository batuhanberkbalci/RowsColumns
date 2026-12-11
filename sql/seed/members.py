"""Seed: user_certifications, penalties — owner: Batuhan Berk Balcı.

Derived from the reservations and usage sessions already in the database, so the data is
consistent with the business rules:

Certifications
  * every member who booked a training-required item gets an ACTIVE certificate for that
    category, granted before their first booking and valid past their last booking (BR-6);
  * extra certificates per training category: some EXPIRED, some REVOKED, some without expiry;
  * Q-06 scenarios per organization (things that happened after booking): one certificate is
    revoked, one is shortened so it expires before an upcoming booking, one is removed (missing).
Penalties
  * no_show reservation -> 'no_show' (3 points); late check-out -> 'late_return' (1–2 points);
    damaged return -> 'damage' (5–8 points); one 'misuse' per organization without reservation.
  * issued by the location's lab manager (misuse: the org admin), never in the future.
"""
from datetime import timedelta


def _grant_from_bookings(cur, ctx):
    cur.execute(
        """
        SELECT r.user_id, c.category_id,
               MIN(r.created_at)::date AS first_booked, MAX(r.end_time)::date AS last_end
        FROM reservations r
        JOIN equipment e            ON e.equipment_id = r.equipment_id
        JOIN equipment_categories c ON c.category_id = e.category_id
        WHERE c.requires_training
        GROUP BY r.user_id, c.category_id
        ORDER BY r.user_id, c.category_id
        """
    )
    n = 0
    for row in cur.fetchall():
        granted = row["first_booked"] - timedelta(days=ctx.rng.randint(7, 60))
        expires = max(granted + timedelta(days=365), row["last_end"] + timedelta(days=30))
        cur.execute(
            """
            INSERT INTO user_certifications (user_id, category_id, granted_at, expires_at, status)
            VALUES (%s, %s, %s, %s, 'active')
            ON CONFLICT (user_id, category_id) DO UPDATE           -- provisional one from the reservations seed
            SET granted_at = EXCLUDED.granted_at, expires_at = EXCLUDED.expires_at, status = 'active'
            """,
            (row["user_id"], row["category_id"], granted, expires),
        )
        n += 1
    # The history trigger logged the provisional + final versions at seed time; replace them with one
    # 'granted' event per certificate, dated on its grant day, so the history reads like real use.
    cur.execute("DELETE FROM certification_history")
    cur.execute(
        """
        INSERT INTO certification_history (user_id, category_id, action, granted_at, expires_at, status,
                                           changed_by, changed_at)
        SELECT uc.user_id, uc.category_id, 'granted', uc.granted_at, uc.expires_at, uc.status,
               (SELECT s.user_id FROM users s JOIN users m ON m.organization_id = s.organization_id
                 WHERE m.user_id = uc.user_id AND s.role = 'lab_manager' ORDER BY s.user_id LIMIT 1),
               uc.granted_at + TIME '10:00'
        FROM user_certifications uc
        """
    )
    return n


def _extra_certificates(cur, ctx):
    """Expired / revoked / no-expiry certificates for members without bookings in that category."""
    today = ctx.now.date()
    cur.execute(
        """
        SELECT c.category_id, c.organization_id
        FROM equipment_categories c
        WHERE c.requires_training
        ORDER BY c.category_id
        """
    )
    n = 0
    for cat in cur.fetchall():
        cur.execute(
            """
            SELECT u.user_id
            FROM users u
            WHERE u.organization_id = %s AND u.role = 'member' AND u.status = 'approved'
              AND NOT EXISTS (SELECT 1 FROM user_certifications uc
                              WHERE uc.user_id = u.user_id AND uc.category_id = %s)
            ORDER BY u.user_id
            """,
            (cat["organization_id"], cat["category_id"]),
        )
        free = [r["user_id"] for r in cur.fetchall()]
        ctx.rng.shuffle(free)
        kinds = [
            (today - timedelta(days=420), today - timedelta(days=40), "active"),    # expired
            (today - timedelta(days=100), today + timedelta(days=265), "revoked"),  # revoked
            (today - timedelta(days=30), None, "active"),                            # no expiry
        ]
        for user_id, (granted, expires, status) in zip(free, kinds):
            cur.execute(
                """
                INSERT INTO user_certifications (user_id, category_id, granted_at, expires_at, status)
                VALUES (%s, %s, %s, %s, %s)
                """,
                (user_id, cat["category_id"], granted, expires, status),
            )
            n += 1
    return n


def _risk_scenarios(cur):
    """Create one revoked / expires-before-end / missing case per organization for Q-06."""
    cur.execute(
        """
        SELECT DISTINCT ON (c.organization_id, r.user_id, c.category_id)
               c.organization_id, r.user_id, c.category_id, r.start_time
        FROM reservations r
        JOIN equipment e            ON e.equipment_id = r.equipment_id
        JOIN equipment_categories c ON c.category_id = e.category_id
        WHERE c.requires_training AND r.status = 'booked' AND r.start_time > NOW()
        ORDER BY c.organization_id, r.user_id, c.category_id, r.start_time
        """
    )
    per_org = {}
    for row in cur.fetchall():
        per_org.setdefault(row["organization_id"], []).append(row)
    changed = 0
    for rows in per_org.values():
        rows.sort(key=lambda r: r["start_time"])
        for action, row in zip(("revoke", "shorten", "remove"), rows):
            key = (row["user_id"], row["category_id"])
            if action == "revoke":
                cur.execute(
                    "UPDATE user_certifications SET status = 'revoked' WHERE user_id = %s AND category_id = %s", key
                )
            elif action == "shorten":
                cur.execute(
                    """
                    UPDATE user_certifications
                    SET expires_at = GREATEST(%s::date - 1, granted_at + 1)
                    WHERE user_id = %s AND category_id = %s
                    """,
                    (row["start_time"], *key),
                )
            else:
                cur.execute("DELETE FROM user_certifications WHERE user_id = %s AND category_id = %s", key)
            changed += 1
    return changed


def _penalties(cur, ctx):
    n = 0
    # no-show
    cur.execute(
        """
        SELECT r.reservation_id, r.user_id, r.end_time, l.manager_id
        FROM reservations r
        JOIN equipment e ON e.equipment_id = r.equipment_id
        JOIN locations l ON l.location_id = e.location_id
        WHERE r.status = 'no_show'
        ORDER BY r.reservation_id
        """
    )
    for r in cur.fetchall():
        cur.execute(
            """
            INSERT INTO penalties (user_id, reservation_id, issued_by, reason, points, issued_at, notes)
            VALUES (%s, %s, %s, 'no_show', 3, LEAST(%s + INTERVAL '1 hour', NOW()::timestamp), %s)
            """,
            (r["user_id"], r["reservation_id"], r["manager_id"], r["end_time"], "Did not show up."),
        )
        n += 1
    # late return and damage, from usage sessions
    cur.execute(
        """
        SELECT r.reservation_id, r.user_id, r.end_time, s.checked_out_at, s.return_condition, l.manager_id
        FROM usage_sessions s
        JOIN reservations r ON r.reservation_id = s.reservation_id
        JOIN equipment e    ON e.equipment_id = r.equipment_id
        JOIN locations l    ON l.location_id = e.location_id
        WHERE s.checked_out_at IS NOT NULL
          AND (s.checked_out_at > r.end_time + INTERVAL '15 minutes' OR s.return_condition = 'damaged')
        ORDER BY r.reservation_id
        """
    )
    for r in cur.fetchall():
        issued_at = min(r["checked_out_at"] + timedelta(minutes=10), ctx.now)
        if r["checked_out_at"] > r["end_time"] + timedelta(minutes=15):
            late = int((r["checked_out_at"] - r["end_time"]).total_seconds() // 60)
            cur.execute(
                """
                INSERT INTO penalties (user_id, reservation_id, issued_by, reason, points, issued_at, notes)
                VALUES (%s, %s, %s, 'late_return', %s, %s, %s)
                """,
                (r["user_id"], r["reservation_id"], r["manager_id"], 2 if late > 40 else 1, issued_at,
                 f"Returned {late} minutes late."),
            )
            n += 1
        if r["return_condition"] == "damaged":
            cur.execute(
                """
                INSERT INTO penalties (user_id, reservation_id, issued_by, reason, points, issued_at, notes)
                VALUES (%s, %s, %s, 'damage', %s, %s, %s)
                """,
                (r["user_id"], r["reservation_id"], r["manager_id"], ctx.rng.randint(5, 8), issued_at,
                 "Damage found at check-out."),
            )
            n += 1
    # one misuse per organization (no related reservation), issued by the org admin
    cur.execute("SELECT organization_id FROM organizations ORDER BY organization_id")
    for org in cur.fetchall():
        cur.execute(
            "SELECT user_id FROM users WHERE organization_id = %s AND role = 'org_admin' ORDER BY user_id LIMIT 1",
            (org["organization_id"],),
        )
        admin = cur.fetchone()
        cur.execute(
            """
            SELECT user_id FROM users
            WHERE organization_id = %s AND role = 'member' AND status = 'approved'
            ORDER BY user_id
            """,
            (org["organization_id"],),
        )
        members = [r["user_id"] for r in cur.fetchall()]
        if not members:
            continue
        cur.execute(
            """
            INSERT INTO penalties (user_id, reservation_id, issued_by, reason, points, issued_at, notes)
            VALUES (%s, NULL, %s, 'misuse', 4, %s, %s)
            """,
            (ctx.rng.choice(members), admin["user_id"] if admin else None, ctx.now - timedelta(days=10),
             "Used the workshop outside opening hours."),
        )
        n += 1
    return n


def seed(cur, ctx):
    granted = _grant_from_bookings(cur, ctx)
    extra = _extra_certificates(cur, ctx)
    risk = _risk_scenarios(cur)
    penalties = _penalties(cur, ctx)
    cur.execute("SELECT COUNT(*) AS n FROM user_certifications")
    certs = cur.fetchone()["n"]
    return {"user_certifications": certs, "penalties": penalties,
            "(from bookings / extra / Q-06 cases)": f"{granted}/{extra}/{risk}"}
