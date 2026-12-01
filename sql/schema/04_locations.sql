-- Table 4: locations
-- Owner: İsmail Al Hamdosh (FR-04)          Source: Milestone 2, Section 6, Table 4
-- App check: manager_id must be a lab_manager of the same organization.
CREATE TABLE locations (
    location_id     SERIAL       PRIMARY KEY,
    organization_id INT          NOT NULL
                    REFERENCES organizations (organization_id) ON DELETE CASCADE,
    manager_id      INT          REFERENCES users (user_id) ON DELETE SET NULL,
    name            VARCHAR(100) NOT NULL,
    address         VARCHAR(255) NOT NULL,
    opening_time    TIME         NOT NULL,
    closing_time    TIME         NOT NULL,
    CONSTRAINT uq_location_name_per_org UNIQUE (organization_id, name),
    CONSTRAINT chk_location_hours CHECK (closing_time > opening_time)
);
