-- Table 7: maintenance_records
-- Owner: Abdullah Khanji (FR-08, FR-09)     Source: Milestone 2, Section 6, Table 7
CREATE TABLE maintenance_records (
    maintenance_id SERIAL        PRIMARY KEY,
    equipment_id   INT           NOT NULL
                   REFERENCES equipment (equipment_id) ON DELETE RESTRICT,
    technician_id  INT           REFERENCES users (user_id) ON DELETE SET NULL,
    type           VARCHAR(20)   NOT NULL
                   CHECK (type IN ('preventive', 'repair', 'calibration')),
    planned_start  TIMESTAMP     NOT NULL,
    planned_end    TIMESTAMP     NOT NULL,
    actual_end     TIMESTAMP,
    cost           NUMERIC(10,2) CHECK (cost >= 0),
    status         VARCHAR(20)   NOT NULL DEFAULT 'planned'
                   CHECK (status IN ('planned', 'in_progress', 'completed', 'cancelled')),
    notes          TEXT,
    CONSTRAINT chk_maintenance_period CHECK (planned_end > planned_start),
    -- M2 feedback: a completed record must have actual_end, any other status must not.
    CONSTRAINT chk_maintenance_actual_end
        CHECK ((status = 'completed') = (actual_end IS NOT NULL)),
    CONSTRAINT chk_maintenance_actual_after_start
        CHECK (actual_end IS NULL OR actual_end >= planned_start)
);

-- NFR-04: conflict check with reservations.
CREATE INDEX idx_maintenance_equipment_start ON maintenance_records (equipment_id, planned_start);
