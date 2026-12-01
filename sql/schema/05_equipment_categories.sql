-- Table 5: equipment_categories
-- Owner: İsmail Al Hamdosh (FR-05)          Source: Milestone 2, Section 6, Table 5
CREATE TABLE equipment_categories (
    category_id                SERIAL      PRIMARY KEY,
    organization_id            INT         NOT NULL
                               REFERENCES organizations (organization_id) ON DELETE CASCADE,
    name                       VARCHAR(80) NOT NULL,
    description                TEXT,
    max_session_hours          INT         NOT NULL CHECK (max_session_hours > 0),
    requires_training          BOOLEAN     NOT NULL DEFAULT FALSE,
    maintenance_interval_hours INT         CHECK (maintenance_interval_hours > 0),  -- NULL = none
    CONSTRAINT uq_category_name_per_org UNIQUE (organization_id, name)
);
