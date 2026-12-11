-- Cross-table integrity rules enforced by PostgreSQL itself (TA feedback: restrictions must not live
-- only in the Flask code). A CHECK constraint can only see its own row, so rules that compare a row
-- with rows of other tables are BEFORE triggers. They raise SQLSTATE 23514 (check_violation) with the
-- trigger name as constraint name, so they behave like CHECK constraints for the application.
--
-- A trigger only judges rows whose referenced rows exist; an unknown id is left to the foreign key,
-- which then reports a foreign_key_violation as usual.
--
-- The Flask query functions still check the same rules first, to give friendly messages; the
-- triggers guarantee them for every client (psql, seed script, a buggy route).
--
-- Rules already enforced declaratively elsewhere:
--   * user's tier of the same organization        -> composite FK fk_users_tier_same_org     (03)
--   * location manager of the same organization   -> composite FK fk_locations_manager_same_org (04)
--   * no overlapping active bookings              -> exclusion constraint excl_reservation_overlap (08)
--   * reservation status <-> usage session         -> deferred constraint trigger (09)
--   * certificate history                          -> trg_certification_history (12)

CREATE OR REPLACE FUNCTION raise_rule(rule TEXT, msg TEXT) RETURNS void AS $$
BEGIN
    RAISE EXCEPTION '%', msg USING ERRCODE = 'check_violation', CONSTRAINT = rule;
END;
$$ LANGUAGE plpgsql;

-- ------------------------------------------------------------------------------------------
-- locations (İsmail): the manager must be an approved, active lab manager (BR-0, FR-04).
-- (Same organization is already guaranteed by fk_locations_manager_same_org.)
-- ------------------------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION check_location_manager() RETURNS trigger AS $$
BEGIN
    -- a manager of another organization (or an unknown id) is rejected by the composite FK
    IF NEW.manager_id IS NOT NULL
       AND EXISTS (SELECT 1 FROM users WHERE user_id = NEW.manager_id AND organization_id = NEW.organization_id)
       AND NOT EXISTS (
        SELECT 1 FROM users
        WHERE user_id = NEW.manager_id AND organization_id = NEW.organization_id
          AND role = 'lab_manager' AND status = 'approved' AND is_active) THEN
        PERFORM raise_rule('trg_locations_manager_role',
            'the manager of a location must be an approved, active lab manager of the same organization');
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_locations_manager_role
    BEFORE INSERT OR UPDATE OF manager_id, organization_id ON locations
    FOR EACH ROW EXECUTE FUNCTION check_location_manager();

-- ------------------------------------------------------------------------------------------
-- equipment (Abdullah): category and location of the same organization (BR-0, FR-07).
-- ------------------------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION check_equipment_same_org() RETURNS trigger AS $$
DECLARE
    cat_org INT := (SELECT organization_id FROM equipment_categories WHERE category_id = NEW.category_id);
    loc_org INT := (SELECT organization_id FROM locations WHERE location_id = NEW.location_id);
BEGIN
    IF cat_org IS NOT NULL AND loc_org IS NOT NULL AND cat_org <> loc_org THEN
        PERFORM raise_rule('trg_equipment_same_org',
            'the category and the location of an item must belong to the same organization');
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_equipment_same_org
    BEFORE INSERT OR UPDATE OF category_id, location_id ON equipment
    FOR EACH ROW EXECUTE FUNCTION check_equipment_same_org();

-- ------------------------------------------------------------------------------------------
-- maintenance_records (Abdullah): the technician is staff of the item's organization.
-- ------------------------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION check_maintenance_technician() RETURNS trigger AS $$
BEGIN
    IF NEW.technician_id IS NOT NULL AND EXISTS (SELECT 1 FROM users WHERE user_id = NEW.technician_id)
       AND EXISTS (SELECT 1 FROM equipment WHERE equipment_id = NEW.equipment_id) AND NOT EXISTS (
        SELECT 1 FROM users u
        JOIN locations l ON l.organization_id = u.organization_id
        JOIN equipment e ON e.location_id = l.location_id
        WHERE u.user_id = NEW.technician_id AND e.equipment_id = NEW.equipment_id
          AND u.role IN ('org_admin', 'lab_manager')) THEN
        PERFORM raise_rule('trg_maintenance_technician',
            'the technician must be a staff member of the organization that owns the item');
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_maintenance_technician
    BEFORE INSERT OR UPDATE OF technician_id, equipment_id ON maintenance_records
    FOR EACH ROW EXECUTE FUNCTION check_maintenance_technician();

-- ------------------------------------------------------------------------------------------
-- reservations (Malek): the booking rules of FR-10 (BR-0, BR-2, BR-4, BR-5, BR-6, BR-7).
--   always:                  member and item of the same organization
--   when a row becomes / stays 'booked' with new times, item or user (new booking, reschedule,
--   re-activation): member approved + active; item 'available'; length <= category maximum;
--   inside the location's opening hours of one day; no planned / in-progress maintenance;
--   and for bookings in the future: tier limits and a valid training certificate.
-- The item and member rows are locked (FOR UPDATE), so concurrent bookings are serialized here too.
-- Later changes (certificate revoked, tier lowered) do not invalidate existing bookings — Q-06
-- reports exactly those.
-- ------------------------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION check_reservation_rules() RETURNS trigger AS $$
DECLARE
    u   RECORD;
    it  RECORD;
    hrs NUMERIC := EXTRACT(EPOCH FROM (NEW.end_time - NEW.start_time)) / 3600;
    n   INT;
    used NUMERIC;
BEGIN
    SELECT us.organization_id, us.status, us.is_active, us.tier_id,
           t.max_active_reservations, t.max_hours_per_week, t.max_advance_days
      INTO u
      FROM users us LEFT JOIN membership_tiers t ON t.tier_id = us.tier_id
     WHERE us.user_id = NEW.user_id;
    SELECT e.status, l.organization_id, l.opening_time, l.closing_time,
           c.max_session_hours, c.requires_training, c.category_id
      INTO it
      FROM equipment e
      JOIN locations l            ON l.location_id = e.location_id
      JOIN equipment_categories c ON c.category_id = e.category_id
     WHERE e.equipment_id = NEW.equipment_id;
    IF u.organization_id IS NULL OR it.organization_id IS NULL THEN
        RETURN NEW;                       -- unknown user / item: the foreign key rejects the row
    END IF;

    IF u.organization_id <> it.organization_id THEN
        PERFORM raise_rule('trg_reservation_rules', 'the member and the item belong to different organizations');
    END IF;

    IF NEW.status <> 'booked' OR (TG_OP = 'UPDATE' AND OLD.status = 'booked'
            AND NEW.start_time = OLD.start_time AND NEW.end_time = OLD.end_time
            AND NEW.equipment_id = OLD.equipment_id AND NEW.user_id = OLD.user_id) THEN
        RETURN NEW;                       -- history rows, check-in/out, cancellation: no booking checks
    END IF;

    PERFORM 1 FROM equipment WHERE equipment_id = NEW.equipment_id FOR UPDATE;
    PERFORM 1 FROM users     WHERE user_id = NEW.user_id FOR UPDATE;

    IF u.status <> 'approved' OR NOT u.is_active OR u.tier_id IS NULL THEN
        PERFORM raise_rule('trg_reservation_rules', 'only approved, active members with a tier can book');
    END IF;
    IF it.status <> 'available' THEN
        PERFORM raise_rule('trg_reservation_rules', 'the item is ' || it.status || ' and cannot be booked');
    END IF;
    IF hrs > it.max_session_hours THEN
        PERFORM raise_rule('trg_reservation_rules', 'the booking is longer than the category maximum of '
                           || it.max_session_hours || ' h');
    END IF;
    IF NEW.start_time::date <> NEW.end_time::date OR NEW.start_time::time < it.opening_time
       OR NEW.end_time::time > it.closing_time THEN
        PERFORM raise_rule('trg_reservation_rules', 'the booking is outside the opening hours of the location');
    END IF;
    IF EXISTS (SELECT 1 FROM maintenance_records m
               WHERE m.equipment_id = NEW.equipment_id AND m.status IN ('planned', 'in_progress')
                 AND m.planned_start < NEW.end_time AND m.planned_end > NEW.start_time) THEN
        PERFORM raise_rule('trg_reservation_rules', 'the item is under maintenance during the booking');
    END IF;

    IF NEW.start_time > NOW() THEN
        IF NEW.start_time::date - CURRENT_DATE > u.max_advance_days THEN
            PERFORM raise_rule('trg_reservation_rules', 'the booking is further ahead than the tier allows ('
                               || u.max_advance_days || ' days)');
        END IF;
        SELECT COUNT(*) INTO n FROM reservations
         WHERE user_id = NEW.user_id AND status IN ('booked', 'checked_in') AND end_time > NOW()
           AND reservation_id <> NEW.reservation_id;
        IF n >= u.max_active_reservations THEN
            PERFORM raise_rule('trg_reservation_rules', 'the tier allows at most '
                               || u.max_active_reservations || ' active reservations');
        END IF;
        SELECT COALESCE(SUM(EXTRACT(EPOCH FROM (end_time - start_time)) / 3600), 0) INTO used
          FROM reservations
         WHERE user_id = NEW.user_id AND status IN ('booked', 'checked_in', 'completed')
           AND start_time >= date_trunc('week', NEW.start_time)
           AND start_time <  date_trunc('week', NEW.start_time) + INTERVAL '7 days'
           AND reservation_id <> NEW.reservation_id;
        IF used + hrs > u.max_hours_per_week THEN
            PERFORM raise_rule('trg_reservation_rules', 'the tier allows ' || u.max_hours_per_week
                               || ' h per week');
        END IF;
        IF it.requires_training AND NOT EXISTS (
            SELECT 1 FROM user_certifications uc
            WHERE uc.user_id = NEW.user_id AND uc.category_id = it.category_id AND uc.status = 'active'
              AND (uc.expires_at IS NULL OR uc.expires_at >= NEW.end_time::date)) THEN
            PERFORM raise_rule('trg_reservation_rules',
                'the item requires a training certificate valid until the end of the booking');
        END IF;
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_reservation_rules
    BEFORE INSERT OR UPDATE ON reservations
    FOR EACH ROW EXECUTE FUNCTION check_reservation_rules();

-- reservations (Malek): history is kept. Reservations that were used or missed (checked_in,
-- completed, no_show) are the basis of usage history, penalties and Q-05, so they cannot be deleted;
-- only booked or cancelled ones can (e.g. created by mistake).
CREATE OR REPLACE FUNCTION keep_reservation_history() RETURNS trigger AS $$
BEGIN
    IF OLD.status IN ('checked_in', 'completed', 'no_show') THEN
        PERFORM raise_rule('trg_reservation_keep_history',
            'reservation ' || OLD.reservation_id || ' is ' || OLD.status
            || ' and part of the usage history; it cannot be deleted');
    END IF;
    RETURN OLD;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_reservation_keep_history
    BEFORE DELETE ON reservations
    FOR EACH ROW EXECUTE FUNCTION keep_reservation_history();

-- ------------------------------------------------------------------------------------------
-- usage_sessions (Malek): the person who checks in is staff of the item's organization.
-- ------------------------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION check_session_staff() RETURNS trigger AS $$
BEGIN
    IF NEW.checked_in_by IS NOT NULL AND EXISTS (SELECT 1 FROM users WHERE user_id = NEW.checked_in_by)
       AND EXISTS (SELECT 1 FROM reservations WHERE reservation_id = NEW.reservation_id) AND NOT EXISTS (
        SELECT 1 FROM reservations r
        JOIN equipment e ON e.equipment_id = r.equipment_id
        JOIN locations l ON l.location_id = e.location_id
        JOIN users s     ON s.user_id = NEW.checked_in_by AND s.organization_id = l.organization_id
        WHERE r.reservation_id = NEW.reservation_id AND s.role IN ('org_admin', 'lab_manager')) THEN
        PERFORM raise_rule('trg_session_staff',
            'check-in must be done by a staff member of the organization that owns the item');
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_session_staff
    BEFORE INSERT OR UPDATE OF checked_in_by ON usage_sessions
    FOR EACH ROW EXECUTE FUNCTION check_session_staff();

-- ------------------------------------------------------------------------------------------
-- user_certifications (Batuhan): member and category of the same organization, and the category
-- requires training (FR-13).
-- ------------------------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION check_certification_rules() RETURNS trigger AS $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM users WHERE user_id = NEW.user_id)
       OR NOT EXISTS (SELECT 1 FROM equipment_categories WHERE category_id = NEW.category_id) THEN
        RETURN NEW;                       -- unknown user / category: the foreign key rejects the row
    END IF;
    IF NOT EXISTS (
        SELECT 1 FROM users u JOIN equipment_categories c ON c.organization_id = u.organization_id
        WHERE u.user_id = NEW.user_id AND c.category_id = NEW.category_id) THEN
        PERFORM raise_rule('trg_certification_rules',
            'the member and the category of a certificate must belong to the same organization');
    END IF;
    IF NOT (SELECT requires_training FROM equipment_categories WHERE category_id = NEW.category_id) THEN
        PERFORM raise_rule('trg_certification_rules', 'certificates exist only for training-required categories');
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_certification_rules
    BEFORE INSERT OR UPDATE OF user_id, category_id ON user_certifications
    FOR EACH ROW EXECUTE FUNCTION check_certification_rules();

-- ------------------------------------------------------------------------------------------
-- penalties (Batuhan, BR-10): the issuer is staff of the member's organization and the optional
-- reservation was made by the penalized member.
-- ------------------------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION check_penalty_rules() RETURNS trigger AS $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM users WHERE user_id = NEW.user_id) THEN
        RETURN NEW;                       -- unknown member: the foreign key rejects the row
    END IF;
    IF NEW.issued_by IS NOT NULL AND EXISTS (SELECT 1 FROM users WHERE user_id = NEW.issued_by) AND NOT EXISTS (
        SELECT 1 FROM users m JOIN users s ON s.organization_id = m.organization_id
        WHERE m.user_id = NEW.user_id AND s.user_id = NEW.issued_by
          AND s.role IN ('org_admin', 'lab_manager')) THEN
        PERFORM raise_rule('trg_penalty_rules',
            'a penalty must be issued by a staff member of the member''s organization');
    END IF;
    IF NEW.reservation_id IS NOT NULL
       AND EXISTS (SELECT 1 FROM reservations WHERE reservation_id = NEW.reservation_id) AND NOT EXISTS (
        SELECT 1 FROM reservations WHERE reservation_id = NEW.reservation_id AND user_id = NEW.user_id) THEN
        PERFORM raise_rule('trg_penalty_rules', 'the linked reservation was made by a different member');
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_penalty_rules
    BEFORE INSERT OR UPDATE OF user_id, reservation_id, issued_by ON penalties
    FOR EACH ROW EXECUTE FUNCTION check_penalty_rules();
