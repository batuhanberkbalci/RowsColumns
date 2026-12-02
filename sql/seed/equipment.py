"""Seed: equipment, maintenance_records — owner: Abdullah Khanji.

STATUS: dev-size placeholder data (2 items per category, a few maintenance periods per org).
TODO(Abdullah): grow to the Milestone 2 targets (~60 items, ~100 maintenance records over the
last 6 months plus future periods). Category and location of an item must belong to the same
organization; planned periods must not overlap active reservations (reservations are seeded
after this module and skip maintenance periods).
"""
from datetime import datetime, timedelta

MODELS = {
    "3D Printer": ["Prusa MK4", "Bambu Lab X1 Carbon"],
    "3D Printer (FDM)": ["Prusa MK4", "Bambu Lab X1 Carbon"],
    "3D Printer (Resin)": ["Formlabs Form 3+", "Elegoo Saturn 3"],
    "Laser Cutter": ["Epilog Fusion Edge 24", "Trotec Speedy 100"],
    "Oscilloscope": ["Rigol DS1054Z", "Keysight DSOX1204G"],
    "Soldering Station": ["Weller WE1010", "Hakko FX-888D"],
    "Multimeter Kit": ["Fluke 117", "Brymen BM235"],
    "CNC Router": ["Shapeoko 5 Pro", "Carvey"],
    "Vinyl Cutter": ["Roland GS2-24", "Cricut Maker 3"],
    "Sewing Machine": ["Brother CS7000X", "Janome HD3000"],
    "Electronics Kit": ["Arduino Starter Kit", "Raspberry Pi 5 Kit"],
    "DSLR Camera": ["Canon EOS R6 Mark II", "Sony A7 IV"],
    "Studio Lighting Kit": ["Godox SL60W Kit", "Aputure Amaran 200d"],
    "Audio Recorder": ["Zoom H6", "Tascam DR-40X"],
    "Mixing Console": ["Yamaha MG16XU", "Allen & Heath ZED-16"],
    "Green Screen Booth": ["Chroma Booth A", "Chroma Booth B"],
    "Lighting Kit": ["Godox SL60W Kit", "Aputure Amaran 200d"],
    "Recording Booth": ["Vocal Booth A", "Vocal Booth B"],
}


def _at(day, hour):
    return datetime.combine(day, datetime.min.time()) + timedelta(hours=hour)


def seed(cur, ctx):
    counts = {"equipment": 0, "maintenance_records": 0}
    today = ctx.now.date()
    cur.execute("SELECT organization_id FROM organizations ORDER BY organization_id")
    for org in cur.fetchall():
        org_id = org["organization_id"]
        cur.execute("SELECT location_id, manager_id FROM locations WHERE organization_id = %s ORDER BY location_id", (org_id,))
        locations = cur.fetchall()
        cur.execute(
            "SELECT category_id, name, requires_training FROM equipment_categories WHERE organization_id = %s ORDER BY category_id",
            (org_id,),
        )
        categories = cur.fetchall()
        training_items = []
        for ci, cat in enumerate(categories):
            for n, model in enumerate(MODELS.get(cat["name"], [f"{cat['name']} A", f"{cat['name']} B"])):
                loc = locations[(ci + n) % len(locations)]
                # second item of the last non-training category is out of service
                status = "out_of_service" if (n == 1 and ci == len(categories) - 2) else "available"
                cur.execute(
                    """
                    INSERT INTO equipment (category_id, location_id, name, model, serial_no, status, purchase_date)
                    VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING equipment_id
                    """,
                    (cat["category_id"], loc["location_id"], f"{cat['name']} #{n + 1}", model,
                     f"SN-{org_id}{ci:02d}{n:02d}-{ctx.rng.randint(10000, 99999)}", status,
                     today - timedelta(days=ctx.rng.randint(200, 900))),
                )
                eq_id = cur.fetchone()["equipment_id"]
                counts["equipment"] += 1
                if cat["requires_training"] and status == "available":
                    training_items.append((eq_id, loc["manager_id"]))

        # Maintenance: one completed period in the past, one planned period in the future,
        # one cancelled — on the first training-required items of the organization.
        for k, (eq_id, tech) in enumerate(training_items[:2]):
            past = today - timedelta(days=20 + k)
            cur.execute(
                """
                INSERT INTO maintenance_records (equipment_id, technician_id, type, planned_start, planned_end,
                                                 actual_end, cost, status, notes)
                VALUES (%s, %s, 'preventive', %s, %s, %s, %s, 'completed', %s)
                """,
                (eq_id, tech, _at(past, 9), _at(past, 17), _at(past, 16), 850 + 150 * k, "Nozzle and belt service."),
            )
            future = today + timedelta(days=6 + k)
            cur.execute(
                """
                INSERT INTO maintenance_records (equipment_id, technician_id, type, planned_start, planned_end, status, notes)
                VALUES (%s, %s, 'calibration', %s, %s, 'planned', %s)
                """,
                (eq_id, tech, _at(future, 9), _at(future, 18), "Scheduled calibration."),
            )
            counts["maintenance_records"] += 2
        if training_items:
            eq_id, tech = training_items[-1]
            day = today + timedelta(days=3)
            cur.execute(
                """
                INSERT INTO maintenance_records (equipment_id, technician_id, type, planned_start, planned_end, status, notes)
                VALUES (%s, %s, 'repair', %s, %s, 'cancelled', %s)
                """,
                (eq_id, tech, _at(day, 10), _at(day, 12), "Cancelled: issue resolved by the member."),
            )
            counts["maintenance_records"] += 1
    return counts
