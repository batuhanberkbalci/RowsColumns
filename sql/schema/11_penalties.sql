-- Table 11: penalties
-- Owner: Batuhan Berk Balcı (FR-14, FR-15)  Source: Milestone 2, Section 6, Table 11
-- Two FKs to users with different roles: user_id (penalized member) and issued_by (staff).
-- App checks (app/members/queries.py): the member, the issuer and the optional reservation all
-- belong to the same organization, and the reservation was made by the penalized member.
CREATE TABLE penalties (
    penalty_id     SERIAL      PRIMARY KEY,
    user_id        INT         NOT NULL REFERENCES users (user_id) ON DELETE RESTRICT,
    reservation_id INT         REFERENCES reservations (reservation_id) ON DELETE SET NULL,
    issued_by      INT         REFERENCES users (user_id) ON DELETE SET NULL,
    reason         VARCHAR(20) NOT NULL
                   CHECK (reason IN ('no_show', 'late_return', 'damage', 'misuse')),
    points         INT         NOT NULL CHECK (points BETWEEN 1 AND 10),
    issued_at      TIMESTAMP   NOT NULL DEFAULT NOW(),
    notes          TEXT
);

-- Penalty history / point total per member (FR-15, Q-06).
CREATE INDEX idx_penalties_user ON penalties (user_id);
