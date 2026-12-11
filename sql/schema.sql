-- Full schema in FK dependency order (psql only: \ir includes files relative to this one).
--   psql "$DATABASE_URL" -f sql/schema.sql
-- Or, without psql:  python sql/init_db.py
-- Each table lives in its own file under sql/schema/, owned by the member responsible for it.
\set ON_ERROR_STOP on
\ir schema/01_organizations.sql
\ir schema/02_membership_tiers.sql
\ir schema/03_users.sql
\ir schema/04_locations.sql
\ir schema/05_equipment_categories.sql
\ir schema/06_equipment.sql
\ir schema/07_maintenance_records.sql
\ir schema/08_reservations.sql
\ir schema/09_usage_sessions.sql
\ir schema/10_user_certifications.sql
\ir schema/11_penalties.sql
\ir schema/12_certification_history.sql
\ir schema/13_integrity_rules.sql
