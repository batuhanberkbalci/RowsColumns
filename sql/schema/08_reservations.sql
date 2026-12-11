-- Table 8: reservations
-- Owner: Malek Al Soufi (FR-10, FR-11)      Source: Milestone 2, Section 6, Table 8
-- App checks in the booking transaction (NFR-05): no overlap, no maintenance period, equipment
-- status, duration <= category max_session_hours, tier limits, valid certification
-- (app.members.queries.has_valid_certification), same organization.
--
-- M2 feedback (NFR-05, concurrency): the overlap rule BR-3 is ALSO enforced by the database with an
-- exclusion constraint, so two concurrent transactions can never both insert overlapping active
-- bookings, even if both passed the SELECT check. The booking transaction additionally locks the
-- equipment row (SELECT ... FOR UPDATE) so concurrent bookings of one item run one after another.
-- btree_gist lets an exclusion constraint combine "=" on an INT with "&&" on a range.
CREATE EXTENSION IF NOT EXISTS btree_gist;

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
    CONSTRAINT chk_reservation_period CHECK (end_time > start_time),
    -- BR-3: active reservations of one item never overlap; [start, end) so back-to-back slots are allowed.
    CONSTRAINT excl_reservation_overlap EXCLUDE USING gist (
        equipment_id WITH =,
        tsrange(start_time, end_time, '[)') WITH &&
    ) WHERE (status IN ('booked', 'checked_in'))
);

-- NFR-04: overlap check and "my reservations" pages.
CREATE INDEX idx_reservations_equipment_start ON reservations (equipment_id, start_time);
CREATE INDEX idx_reservations_user ON reservations (user_id);
