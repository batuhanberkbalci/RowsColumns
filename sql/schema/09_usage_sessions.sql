-- Table 9: usage_sessions
-- Owner: Malek Al Soufi (FR-12)             Source: Milestone 2, Section 6, Table 9
-- 1:1 with reservations: reservation_id is NOT NULL UNIQUE.
CREATE TABLE usage_sessions (
    session_id       SERIAL      PRIMARY KEY,
    reservation_id   INT         NOT NULL UNIQUE
                     REFERENCES reservations (reservation_id) ON DELETE CASCADE,
    checked_in_by    INT         REFERENCES users (user_id) ON DELETE SET NULL,
    checked_in_at    TIMESTAMP   NOT NULL,
    checked_out_at   TIMESTAMP,
    return_condition VARCHAR(20)
                     CHECK (return_condition IN ('good', 'minor_issue', 'damaged')),
    notes            TEXT,
    CONSTRAINT chk_session_period CHECK (checked_out_at > checked_in_at),
    -- the returned condition is recorded exactly when the item is checked out
    CONSTRAINT chk_session_return CHECK ((checked_out_at IS NULL) = (return_condition IS NULL))
);

-- ---------------------------------------------------------------------------------------------
-- M2 feedback: reservations.status 'checked_in' / 'completed' must agree with usage_sessions.
-- A CHECK cannot look at another table, so a CONSTRAINT TRIGGER enforces it:
--     status = 'checked_in'  <=>  a session exists and checked_out_at IS NULL
--     status = 'completed'   <=>  a session exists and checked_out_at IS NOT NULL
--     booked / cancelled / no_show  =>  no session
-- DEFERRABLE INITIALLY DEFERRED: the check runs at COMMIT, so check-in (INSERT session + UPDATE
-- status) and check-out (UPDATE session + UPDATE status) can be two statements in one transaction.
-- ---------------------------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION check_reservation_session_consistency() RETURNS trigger AS $$
DECLARE
    rid      INT;
    affected_ids INT[];
    r_status VARCHAR(20);
    s_exists BOOLEAN;
    s_open   BOOLEAN;
BEGIN
    IF TG_OP = 'DELETE' THEN
        affected_ids := ARRAY[OLD.reservation_id];
    ELSIF TG_OP = 'UPDATE' THEN
        -- A session reassignment affects BOTH its old and new reservation.
        affected_ids := ARRAY[OLD.reservation_id, NEW.reservation_id];
    ELSE
        affected_ids := ARRAY[NEW.reservation_id];
    END IF;

    FOREACH rid IN ARRAY affected_ids LOOP
    SELECT status INTO r_status FROM reservations WHERE reservation_id = rid;
    IF NOT FOUND THEN
        CONTINUE;  -- reservation deleted (ON DELETE CASCADE)
    END IF;

    SELECT TRUE, checked_out_at IS NULL INTO s_exists, s_open
    FROM usage_sessions WHERE reservation_id = rid;
    s_exists := COALESCE(s_exists, FALSE);

    IF (r_status = 'checked_in' AND NOT (s_exists AND s_open))
       OR (r_status = 'completed' AND NOT (s_exists AND NOT s_open))
       OR (r_status IN ('booked', 'cancelled', 'no_show') AND s_exists) THEN
        RAISE EXCEPTION 'reservation % has status % but its usage session does not match', rid, r_status
            USING ERRCODE = 'check_violation',
                  CONSTRAINT = 'trg_reservation_session_consistency';
    END IF;
    END LOOP;
    RETURN NULL;
END;
$$ LANGUAGE plpgsql;

CREATE CONSTRAINT TRIGGER trg_reservation_session_consistency
    AFTER INSERT OR UPDATE OF status ON reservations
    DEFERRABLE INITIALLY DEFERRED
    FOR EACH ROW EXECUTE FUNCTION check_reservation_session_consistency();

CREATE CONSTRAINT TRIGGER trg_session_reservation_consistency
    AFTER INSERT OR UPDATE OR DELETE ON usage_sessions
    DEFERRABLE INITIALLY DEFERRED
    FOR EACH ROW EXECUTE FUNCTION check_reservation_session_consistency();
