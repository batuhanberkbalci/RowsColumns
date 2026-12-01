"""Sample-data seeding, split into one module per owner (raw SQL INSERTs only).

Run with:  python sql/init_db.py --reset --seed

Order follows the FK dependencies. Each module reads what it needs from the database with
SELECTs (it does not depend on Python objects of another module), so a teammate can replace
their module without touching the others.

    auth.py          Beytullah   organizations, membership_tiers, users          (dev-size, TODO: grow)
    catalog.py       İsmail      locations, equipment_categories                 (dev-size, TODO: grow)
    equipment.py     Abdullah    equipment, maintenance_records                  (dev-size, TODO: grow)
    reservations.py  Malek       reservations, usage_sessions                    (dev-size, TODO: grow)
    members.py       Batuhan     user_certifications, penalties                  (complete)

All modules run in ONE transaction: if any module fails, nothing is inserted.
"""
from sql.seed import auth, catalog, equipment, members, reservations
from sql.seed.common import SeedContext

MODULES = (auth, catalog, equipment, reservations, members)


def run_all(conn, verbose=True):
    with conn.cursor() as cur:
        ctx = SeedContext.create(cur)
        for module in MODULES:
            counts = module.seed(cur, ctx)
            if verbose:
                pretty = ", ".join(f"{t}={n}" for t, n in counts.items())
                print(f"  seeded    {module.__name__.split('.')[-1]:<13} {pretty}")
    conn.commit()
