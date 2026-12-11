-- Table 2: membership_tiers
-- Owner: Beytullah Kaan Baba (FR-03)        Source: Milestone 2, Section 6, Table 2
CREATE TABLE membership_tiers (
    tier_id                 SERIAL      PRIMARY KEY,
    organization_id         INT         NOT NULL
                            REFERENCES organizations (organization_id) ON DELETE CASCADE,
    name                    VARCHAR(50) NOT NULL,
    max_active_reservations INT         NOT NULL CHECK (max_active_reservations > 0),
    max_hours_per_week      INT         NOT NULL CHECK (max_hours_per_week > 0),
    max_advance_days        INT         NOT NULL CHECK (max_advance_days > 0),
    description             TEXT,
    is_default              BOOLEAN     NOT NULL DEFAULT FALSE,
    CONSTRAINT uq_tier_name_per_org UNIQUE (organization_id, name),
    -- target of the composite FK users (tier_id, organization_id): a user's tier must be of the user's organization
    CONSTRAINT uq_tier_id_org UNIQUE (tier_id, organization_id)
);

-- At most one default tier per organization (partial unique index).
CREATE UNIQUE INDEX uq_one_default_tier_per_org
    ON membership_tiers (organization_id) WHERE is_default;
