-- Table 9: usage_sessions
-- Owner: Malek Al Soufi (FR-12)             Source: Milestone 2, Section 6, Table 9
-- 1:1 with reservations: reservation_id is NOT NULL UNIQUE.
CREATE TABLE usage_sessions (
    session_id       SERIAL      PRIMARY KEY,
    reservation_id   INT         NOT NULL UNIQUE
                     REFERENCES reservations (reservation_id) ON DELETE CASCADE,
    checked_in_by    INT         REFERENCES users (user_id) ON DELETE SET NULL,
    checked_in_at    TIMESTAMP   NOT NULL,
    checked_out_at   TIMESTAMP,
    return_condition VARCHAR(20)
                     CHECK (return_condition IN ('good', 'minor_issue', 'damaged')),
    notes            TEXT,
    CONSTRAINT chk_session_period CHECK (checked_out_at > checked_in_at)
);
