-- Table 8: reservations
-- Owner: Malek Al Soufi (FR-10, FR-11)      Source: Milestone 2, Section 6, Table 8
-- App checks in the booking transaction (NFR-05): no overlap, no maintenance period, equipment
-- status, duration <= category max_session_hours, tier limits, valid certification
-- (app.members.queries.has_valid_certification), same organization.
CREATE TABLE reservations (
    reservation_id SERIAL       PRIMARY KEY,
    user_id        INT          NOT NULL REFERENCES users (user_id) ON DELETE RESTRICT,
    equipment_id   INT          NOT NULL REFERENCES equipment (equipment_id) ON DELETE RESTRICT,
    start_time     TIMESTAMP    NOT NULL,
    end_time       TIMESTAMP    NOT NULL,
    status         VARCHAR(20)  NOT NULL DEFAULT 'booked'
                   CHECK (status IN ('booked', 'checked_in', 'completed', 'cancelled', 'no_show')),
    purpose        VARCHAR(255),
    created_at     TIMESTAMP    NOT NULL DEFAULT NOW(),
    CONSTRAINT chk_reservation_period CHECK (end_time > start_time)
);

-- NFR-04: overlap check and "my reservations" pages.
CREATE INDEX idx_reservations_equipment_start ON reservations (equipment_id, start_time);
CREATE INDEX idx_reservations_user ON reservations (user_id);
