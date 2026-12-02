-- Table 6: equipment
-- Owner: Abdullah Khanji (FR-07)            Source: Milestone 2, Section 6, Table 6
-- App check: category and location belong to the same organization.
CREATE TABLE equipment (
    equipment_id  SERIAL       PRIMARY KEY,
    category_id   INT          NOT NULL
                  REFERENCES equipment_categories (category_id) ON DELETE RESTRICT,
    location_id   INT          NOT NULL
                  REFERENCES locations (location_id) ON DELETE RESTRICT,
    name          VARCHAR(100) NOT NULL,
    model         VARCHAR(100),
    serial_no     VARCHAR(50)  NOT NULL UNIQUE,
    status        VARCHAR(20)  NOT NULL DEFAULT 'available'
                  CHECK (status IN ('available', 'out_of_service', 'retired')),
    purchase_date DATE
);

-- NFR-04: indexes on frequently searched foreign keys.
CREATE INDEX idx_equipment_category ON equipment (category_id);
CREATE INDEX idx_equipment_location ON equipment (location_id);
