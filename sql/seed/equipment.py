"""Seed: equipment, maintenance_records — owner: Abdullah Khanji.

Targets from Milestone 2: ~60 items (4 per category, 15 categories) and ~100 maintenance records
over the last 6 months plus future periods.

Rules the data obeys (checked in tests/test_seed_consistency.py):
  * category and location of an item belong to the same organization;
  * per organization: 2 items are out_of_service (each with an in-progress repair covering now),
    1 item is retired (only past, completed maintenance);
  * maintenance periods of one item never overlap each other and lie inside the opening hours
    of the item's location (the in-progress repairs of out-of-service items run several days);
  * completed records have actual_end and cost, planned / in_progress / cancelled have neither cost
    nor actual_end;
  * reservations are seeded AFTER this module and skip every non-cancelled maintenance period.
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

ITEMS_PER_CATEGORY = 4

TYPE_CHOICES = ["preventive"] * 6 + ["calibration"] * 2 + ["repair"] * 2
COST_RANGE = {"preventive": (150, 900), "calibration": (300, 1200), "repair": (400, 3000)}
NOTES = {
    "preventive": ["Routine service and cleaning.", "Lubrication and belt check.", "Replaced worn consumables."],
    "calibration": ["Calibrated against the reference standard.", "Alignment and accuracy check."],
    "repair": ["Replaced a faulty part.", "Fixed a power supply problem.", "Repaired after a user report."],
}


def _at(day, hour, minute=0):
    return datetime.combine(day, datetime.min.time()) + timedelta(hours=hour, minutes=minute)


def _free(busy, start, end):
    return not any(start < b_end and end > b_start for b_start, b_end in busy)


def seed(cur, ctx):
    rng = ctx.rng
    now = ctx.now
    today = now.date()
    counts = {"equipment": 0, "maintenance_records": 0}

    cur.execute("SELECT organization_id FROM organizations ORDER BY organization_id")
    for org in cur.fetchall():
        org_id = org["organization_id"]
        cur.execute(
            """SELECT location_id, manager_id, opening_time, closing_time
               FROM locations WHERE organization_id = %s ORDER BY location_id""",
            (org_id,),
        )
        locations = cur.fetchall()
        cur.execute(
            """SELECT category_id, name FROM equipment_categories
               WHERE organization_id = %s ORDER BY category_id""",
            (org_id,),
        )
        categories = cur.fetchall()
        cur.execute(
            """SELECT user_id FROM users WHERE organization_id = %s AND role = 'lab_manager'
               AND status = 'approved' ORDER BY user_id""",
            (org_id,),
        )
        managers = [r["user_id"] for r in cur.fetchall()]

        # ---- equipment --------------------------------------------------------------------
        items = []  # dicts: id, status, location row
        for ci, cat in enumerate(categories):
            models = MODELS.get(cat["name"], [f"{cat['name']} A", f"{cat['name']} B"])
            for n in range(ITEMS_PER_CATEGORY):
                loc = locations[(ci + n) % len(locations)]
                cur.execute(
                    """
                    INSERT INTO equipment (category_id, location_id, name, model, serial_no, status, purchase_date)
                    VALUES (%s, %s, %s, %s, %s, 'available', %s) RETURNING equipment_id
                    """,
                    (cat["category_id"], loc["location_id"], f"{cat['name']} #{n + 1}", models[n % len(models)],
                     f"SN-{org_id}{ci:02d}{n:02d}-{rng.randint(10000, 99999)}",
                     today - timedelta(days=rng.randint(200, 1400))),
                )
                items.append({"id": cur.fetchone()["equipment_id"], "loc": loc, "status": "available"})
                counts["equipment"] += 1

        # Fixed special cases per organization: 1 retired item, 2 out-of-service items.
        retired, broken = items[3], [items[len(items) // 3], items[2 * len(items) // 3]]
        retired["status"] = "retired"
        for it in broken:
            it["status"] = "out_of_service"
        for it in [retired] + broken:
            cur.execute("UPDATE equipment SET status = %s WHERE equipment_id = %s", (it["status"], it["id"]))

        # ---- maintenance ------------------------------------------------------------------
        def add(it, type_, start, end, status, actual_end=None, cost=None, notes=None):
            tech = it["loc"]["manager_id"] or (rng.choice(managers) if managers else None)
            cur.execute(
                """
                INSERT INTO maintenance_records (equipment_id, technician_id, type, planned_start, planned_end,
                                                 actual_end, cost, status, notes)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (it["id"], tech, type_, start, end, actual_end, cost, status, notes),
            )
            counts["maintenance_records"] += 1

        def slot(it, day, hours):
            """(start, end) of `hours` whole hours inside the item's location opening hours."""
            open_h = it["loc"]["opening_time"].hour + (1 if it["loc"]["opening_time"].minute else 0)
            close_h = it["loc"]["closing_time"].hour
            hours = min(hours, close_h - open_h)
            first = rng.randint(open_h, close_h - hours)
            return _at(day, first), _at(day, first + hours)

        for it in items:
            busy = []

            if it in broken:  # out of service: repair in progress, runs over several days
                start = _at(today - timedelta(days=1), 9)
                end = _at(today + timedelta(days=rng.randint(2, 4)), 17)
                busy.append((start, end))
                add(it, "repair", start, end, "in_progress", notes="Waiting for a replacement part.")

            # past completed records (1-2 per item, last ~6 months); retired item: older history only
            for _ in range(rng.choice([1, 1, 2]) if it["status"] != "retired" else 2):
                for _try in range(6):
                    day = today - timedelta(days=rng.randint(8 if it["status"] != "retired" else 40, 180))
                    start, end = slot(it, day, rng.randint(1, 4))
                    if _free(busy, start, end):
                        break
                else:
                    continue
                busy.append((start, end))
                type_ = rng.choice(TYPE_CHOICES)
                lo, hi = COST_RANGE[type_]
                actual = min(max(end + timedelta(minutes=rng.randint(-30, 60)), start + timedelta(minutes=30)),
                             now - timedelta(minutes=1))
                add(it, type_, start, end, "completed", actual_end=actual,
                    cost=round(rng.randint(lo, hi), -1), notes=rng.choice(NOTES[type_]))

            if it["status"] != "available":
                continue

            # future planned period for about a third of the available items
            if rng.random() < 0.34:
                for _try in range(6):
                    day = today + timedelta(days=rng.randint(2, 40))
                    start, end = slot(it, day, rng.randint(2, 6))
                    if _free(busy, start, end):
                        busy.append((start, end))
                        add(it, rng.choice(["preventive", "calibration"]), start, end, "planned",
                            notes="Scheduled service.")
                        break

            # a few cancelled periods
            if rng.random() < 0.10:
                for _try in range(6):
                    day = today + timedelta(days=rng.randint(2, 40))
                    start, end = slot(it, day, rng.randint(1, 3))
                    if _free(busy, start, end):
                        busy.append((start, end))
                        add(it, "repair", start, end, "cancelled", notes="Cancelled: issue resolved by the member.")
                        break
    return counts
