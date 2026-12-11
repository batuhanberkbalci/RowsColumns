-- Table 12: certification_history
-- Owner: Batuhan Berk Balcı (FR-13, FR-15, Q-06)     Added in Milestone 3 (TA feedback)
-- user_certifications keeps ONE row per (member, category) — the current certificate. Renewing,
-- revoking or deleting it overwrites that row, so the previous state would be lost. This table is
-- an append-only log of every change, written by a trigger (not by the application), so no change
-- can bypass it — also SQL typed directly in psql.
-- No FK to user_certifications: the history must survive when the certificate row is deleted.
CREATE TABLE certification_history (
    history_id  SERIAL      PRIMARY KEY,
    user_id     INT         NOT NULL REFERENCES users (user_id) ON DELETE CASCADE,
    category_id INT         NOT NULL REFERENCES equipment_categories (category_id) ON DELETE CASCADE,
    action      VARCHAR(20) NOT NULL
                CHECK (action IN ('granted', 'renewed', 'updated', 'revoked', 'deleted')),
    granted_at  DATE,                 -- state of the certificate after the change
    expires_at  DATE,                 --   (for 'deleted': the state that was deleted)
    status      VARCHAR(20) CHECK (status IN ('active', 'revoked')),
    changed_by  INT         REFERENCES users (user_id) ON DELETE SET NULL,  -- staff member who did it
    changed_at  TIMESTAMP   NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_cert_history_pair ON certification_history (user_id, category_id, changed_at);

-- The acting user comes from the transaction setting app.user_id, set by app/db.transaction()
-- for every logged-in request (empty for the seed script / psql -> NULL).
CREATE OR REPLACE FUNCTION log_certification_change() RETURNS trigger AS $$
DECLARE
    v_action VARCHAR(20);
    v_row    user_certifications%ROWTYPE;
    v_by     INT := NULLIF(current_setting('app.user_id', true), '')::INT;
BEGIN
    IF TG_OP = 'INSERT' THEN
        v_action := 'granted';  v_row := NEW;
    ELSIF TG_OP = 'DELETE' THEN
        -- deleted together with its user or category (ON DELETE CASCADE): nothing left to log against
        IF NOT EXISTS (SELECT 1 FROM users WHERE user_id = OLD.user_id)
           OR NOT EXISTS (SELECT 1 FROM equipment_categories WHERE category_id = OLD.category_id) THEN
            RETURN NULL;
        END IF;
        v_action := 'deleted';  v_row := OLD;
    ELSE
        IF NEW IS NOT DISTINCT FROM OLD THEN
            RETURN NULL;                                         -- no real change
        END IF;
        v_row := NEW;
        IF NEW.status = 'revoked' AND OLD.status = 'active' THEN
            v_action := 'revoked';
        ELSIF NEW.status = 'active' AND (OLD.status = 'revoked'
              OR NEW.expires_at IS NULL OR NEW.expires_at > OLD.expires_at) THEN
            v_action := 'renewed';                               -- re-activated or extended
        ELSE
            v_action := 'updated';                               -- e.g. expiry shortened
        END IF;
    END IF;
    IF v_by IS NOT NULL AND NOT EXISTS (SELECT 1 FROM users WHERE user_id = v_by) THEN
        v_by := NULL;
    END IF;
    INSERT INTO certification_history (user_id, category_id, action, granted_at, expires_at, status, changed_by)
    VALUES (v_row.user_id, v_row.category_id, v_action, v_row.granted_at, v_row.expires_at, v_row.status, v_by);
    RETURN NULL;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_certification_history
    AFTER INSERT OR UPDATE OR DELETE ON user_certifications
    FOR EACH ROW EXECUTE FUNCTION log_certification_change();
