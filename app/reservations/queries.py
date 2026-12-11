
from app.errors import RuleViolation


def create_reservation(cur, org_id, user_id, equipment_id, start_time, end_time, purpose=None):
    raise NotImplementedError("TODO(Malek)")


def list_my_reservations(cur, user_id, upcoming_only=False):
    cur.execute("""
        SELECT r.*, e.name AS equipment_name,
               l.name AS location_name
        FROM reservations r
        JOIN equipment e ON r.equipment_id = e.equipment_id
        JOIN locations l ON e.location_id = l.location_id
        JOIN users u ON r.user_id = u.user_id
        WHERE r.user_id = %s
          AND u.organization_id = l.organization_id
          AND (
              NOT %s OR (
                  r.start_time > NOW()
                  AND r.status = 'booked'
              )
          )
        ORDER BY r.start_time DESC
    """, (user_id, upcoming_only))

    return cur.fetchall()


def list_location_reservations(cur, org_id, manager_id):
    raise NotImplementedError("TODO(Malek)")


def reschedule_reservation(cur, org_id, user_id, reservation_id, start_time, end_time):
    raise NotImplementedError("TODO(Malek)")


def cancel_reservation(cur, org_id, reservation_id, by_user):
    cur.execute("""
        UPDATE reservations r
        SET status = 'cancelled'
        FROM equipment e, locations l, users u
        WHERE r.reservation_id = %s
          AND r.equipment_id = e.equipment_id
          AND e.location_id = l.location_id
          AND l.organization_id = %s
          AND u.user_id = %s
          AND u.organization_id = l.organization_id
          AND r.status = 'booked'
          AND r.start_time > NOW()
          AND (
              r.user_id = u.user_id
              OR (
                  u.role = 'lab_manager'
                  AND l.manager_id = u.user_id
              )
          )
        RETURNING r.*
    """, (reservation_id, org_id, by_user))

    row = cur.fetchone()

    if row is None:
        raise RuleViolation("Reservation cannot be cancelled.")

    return row


def check_in(cur, org_id, reservation_id, staff_id, checked_in_at=None):
    raise NotImplementedError("TODO(Malek)")


def check_out(cur, org_id, reservation_id, return_condition, notes=None, checked_out_at=None):
    raise NotImplementedError("TODO(Malek)")


def usage_history(cur, org_id, user_id=None, equipment_id=None):
    raise NotImplementedError("TODO(Malek)")


def utilization_report(cur, org_id):
    cur.execute("""
        WITH equipment_stats AS (
            SELECT
                e.equipment_id,
                e.name AS equipment_name,
                c.category_id,
                c.name AS category_name,
                COUNT(r.reservation_id) AS total_reservations,
                SUM(
                    CASE WHEN r.status = 'no_show'
                         THEN 1 ELSE 0 END
                ) AS no_shows,
                COALESCE(
                    SUM(
                        EXTRACT(EPOCH FROM (
                            s.checked_out_at - s.checked_in_at
                        )) / 3600.0
                    ), 0
                ) AS usage_hours
            FROM equipment e
            JOIN equipment_categories c
                ON e.category_id = c.category_id
            JOIN locations l
                ON e.location_id = l.location_id
            LEFT JOIN reservations r
                ON e.equipment_id = r.equipment_id
                AND r.start_time >= NOW() - INTERVAL '30 days'
                AND r.end_time <= NOW()
                AND r.status IN ('completed', 'no_show')
            LEFT JOIN usage_sessions s
                ON r.reservation_id = s.reservation_id
            WHERE l.organization_id = %s
            GROUP BY e.equipment_id, e.name,
                     c.category_id, c.name
        )
        SELECT
            equipment_id,
            equipment_name,
            category_name,
            total_reservations,
            no_shows,
            ROUND(usage_hours, 2) AS usage_hours,
            COALESCE(
                ROUND(
                    100.0 * no_shows /
                    NULLIF(total_reservations, 0), 2
                ), 0
            ) AS no_show_rate,
            RANK() OVER (
                PARTITION BY category_id
                ORDER BY usage_hours DESC
            ) AS category_rank
        FROM equipment_stats
        ORDER BY category_name, category_rank, equipment_id
    """, (org_id,))

    return cur.fetchall()
