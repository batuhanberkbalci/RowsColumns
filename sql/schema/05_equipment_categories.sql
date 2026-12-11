-- Table 5: equipment_categories
-- Owner: İsmail Al Hamdosh (FR-05)          Source: Milestone 2, Section 6, Table 5
CREATE TABLE IF NOT EXISTS equipment_categories (
    category_id                SERIAL PRIMARY KEY,
    organization_id            INT NOT NULL
        REFERENCES organizations(organization_id) ON DELETE CASCADE,
    name                       VARCHAR(80) NOT NULL,
    description                TEXT,
    max_session_hours          INT NOT NULL,
    requires_training          BOOLEAN NOT NULL DEFAULT FALSE,
    maintenance_interval_hours INT,
    CONSTRAINT uq_categories_org_name UNIQUE (organization_id, name),
    CONSTRAINT chk_categories_session CHECK (max_session_hours > 0),
    CONSTRAINT chk_categories_interval
        CHECK (maintenance_interval_hours IS NULL OR maintenance_interval_hours > 0)
);

CREATE INDEX IF NOT EXISTS idx_categories_org
    ON equipment_categories (organization_id);