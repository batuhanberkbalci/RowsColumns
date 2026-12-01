-- Table 10: user_certifications
-- Owner: Batuhan Berk Balcı (FR-13, FR-15)  Source: Milestone 2, Section 6, Table 10
-- Junction table of the M:N relationship CERTIFIED_FOR (User <-> EquipmentCategory) with the
-- relationship attributes granted_at, expires_at and status.
-- Composite PK => a member has at most one certificate per category; renewal updates the row.
-- App checks (app/members/queries.py, inside the write transaction):
--   * user and category belong to the same organization
--   * the category has requires_training = TRUE
-- A certificate is VALID for a reservation when status = 'active' AND
--   (expires_at IS NULL OR expires_at >= reservation end date).
CREATE TABLE user_certifications (
    user_id     INT         NOT NULL REFERENCES users (user_id) ON DELETE CASCADE,
    category_id INT         NOT NULL REFERENCES equipment_categories (category_id) ON DELETE CASCADE,
    granted_at  DATE        NOT NULL DEFAULT CURRENT_DATE,
    expires_at  DATE,                                   -- NULL = no expiry
    status      VARCHAR(20) NOT NULL DEFAULT 'active'
                CHECK (status IN ('active', 'revoked')),
    CONSTRAINT pk_user_certifications PRIMARY KEY (user_id, category_id),
    CONSTRAINT chk_certification_expiry CHECK (expires_at > granted_at)
);

-- "Certified members of a category" (FR-15): the PK index covers lookups by user_id first,
-- this one covers lookups by category_id.
CREATE INDEX idx_certifications_category ON user_certifications (category_id);
