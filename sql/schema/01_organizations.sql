-- Table 1: organizations
-- Owner: Beytullah Kaan Baba (FR-01)        Source: Milestone 2, Section 6, Table 1
-- Rows are created only by the seed script (no platform-wide admin UI).
CREATE TABLE organizations (
    organization_id SERIAL       PRIMARY KEY,
    name            VARCHAR(120) NOT NULL UNIQUE,
    type            VARCHAR(20)  NOT NULL
                    CHECK (type IN ('university', 'maker_space', 'studio', 'other')),
    contact_email   VARCHAR(120),
    created_at      TIMESTAMP    NOT NULL DEFAULT NOW()
);
