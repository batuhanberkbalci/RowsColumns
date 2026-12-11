-- Table 3: users
-- Owner: Beytullah Kaan Baba (FR-01, FR-02)  Source: Milestone 2, Section 6, Table 3
-- App check (in the write transaction): tier_id must belong to the user's organization.
CREATE TABLE users (
    user_id         SERIAL       PRIMARY KEY,
    organization_id INT          NOT NULL
                    REFERENCES organizations (organization_id) ON DELETE RESTRICT,
    tier_id         INT          REFERENCES membership_tiers (tier_id) ON DELETE RESTRICT,  -- NULL while pending
    full_name       VARCHAR(100) NOT NULL,
    email           VARCHAR(120) NOT NULL UNIQUE,
    password_hash   VARCHAR(255) NOT NULL,
    role            VARCHAR(20)  NOT NULL DEFAULT 'member'
                    CHECK (role IN ('org_admin', 'lab_manager', 'member')),
    student_no      VARCHAR(20),
    status          VARCHAR(20)  NOT NULL DEFAULT 'pending'
                    CHECK (status IN ('pending', 'approved', 'rejected')),
    is_active       BOOLEAN      NOT NULL DEFAULT TRUE,
    created_at      TIMESTAMP    NOT NULL DEFAULT NOW(),
    approved_at     TIMESTAMP,
    CONSTRAINT uq_student_no_per_org UNIQUE (organization_id, student_no)
);

CREATE INDEX idx_users_organization ON users (organization_id);

-- BR-1: e-mail unique regardless of letter case ('Ali@x.com' and 'ali@x.com' are the same account).
CREATE UNIQUE INDEX uq_users_email_lower ON users (lower(email));
