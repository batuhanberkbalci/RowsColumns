-- Table 4: locations
-- Owner: İsmail Al Hamdosh (FR-04)          Source: Milestone 2, Section 6, Table 4
CREATE TABLE IF NOT EXISTS locations (
    location_id     SERIAL PRIMARY KEY,
    organization_id INT NOT NULL
        REFERENCES organizations(organization_id) ON DELETE CASCADE,
    manager_id      INT,
    name            VARCHAR(100) NOT NULL,
    address         VARCHAR(255) NOT NULL,
    opening_time    TIME NOT NULL,
    closing_time    TIME NOT NULL,
    CONSTRAINT uq_locations_org_name UNIQUE (organization_id, name),
    CONSTRAINT chk_locations_hours CHECK (closing_time > opening_time),
    -- The manager must be a user of the SAME organization (composite FK; PostgreSQL 15+ lets
    -- ON DELETE SET NULL clear only manager_id). The lab_manager role is checked by
    -- trg_locations_manager_role (sql/schema/13_integrity_rules.sql).
    CONSTRAINT fk_locations_manager_same_org FOREIGN KEY (manager_id, organization_id)
        REFERENCES users (user_id, organization_id) ON DELETE SET NULL (manager_id)
);

CREATE INDEX IF NOT EXISTS idx_locations_org ON locations (organization_id);