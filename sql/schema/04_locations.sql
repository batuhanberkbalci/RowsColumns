CREATE TABLE IF NOT EXISTS locations (
    location_id     SERIAL PRIMARY KEY,
    organization_id INT NOT NULL
        REFERENCES organizations(organization_id) ON DELETE CASCADE,
    manager_id      INT
        REFERENCES users(user_id) ON DELETE SET NULL,
    name            VARCHAR(100) NOT NULL,
    address         VARCHAR(255) NOT NULL,
    opening_time    TIME NOT NULL,
    closing_time    TIME NOT NULL,
    CONSTRAINT uq_locations_org_name UNIQUE (organization_id, name),
    CONSTRAINT chk_locations_hours CHECK (closing_time > opening_time)
);

CREATE INDEX IF NOT EXISTS idx_locations_org ON locations (organization_id);