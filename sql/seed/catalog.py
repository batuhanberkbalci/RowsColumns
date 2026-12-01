"""Seed: locations, equipment_categories — owner: İsmail Al Hamdosh.

STATUS: dev-size placeholder data (6 locations, 12 categories).
TODO(İsmail): grow to the Milestone 2 targets (~8 locations, ~15 categories) with realistic
names and rooms. Each location's manager must be a lab_manager of the same organization.
"""
from datetime import time

LOCATIONS = {
    "university": [
        ("Fabrication Lab", "EEB Building, Room 1302", time(9), time(18)),
        ("Electronics Lab", "EEB Building, Room 2208", time(9), time(18)),
    ],
    "maker_space": [
        ("Main Workshop", "Moda Cd. 112, Ground Floor", time(10), time(21)),
        ("Digital Fabrication Corner", "Moda Cd. 112, 1st Floor", time(10), time(21)),
    ],
    "studio": [
        ("Photo Studio", "Galata Kulesi Sk. 8, Floor 2", time(9), time(22)),
        ("Sound Room", "Galata Kulesi Sk. 8, Floor 3", time(9), time(22)),
    ],
}

# name, description, max_session_hours, requires_training, maintenance_interval_hours
CATEGORIES = {
    "university": [
        ("3D Printer", "FDM and resin printers.", 4, True, 200),
        ("Laser Cutter", "CO2 laser cutters for wood and acrylic.", 2, True, 100),
        ("Oscilloscope", "Digital storage oscilloscopes.", 3, False, None),
        ("Soldering Station", "Temperature-controlled soldering stations.", 3, False, None),
    ],
    "maker_space": [
        ("3D Printer", "Large-format FDM printers.", 6, True, 250),
        ("CNC Router", "Desktop CNC routers.", 3, True, 80),
        ("Laser Cutter", "CO2 laser cutter.", 2, True, 100),
        ("Electronics Kit", "Arduino / Raspberry Pi kits.", 4, False, None),
    ],
    "studio": [
        ("DSLR Camera", "Full-frame cameras with lenses.", 8, False, None),
        ("Audio Recorder", "Portable field recorders.", 6, False, None),
        ("Lighting Kit", "LED panels and softboxes.", 6, False, None),
        ("Recording Booth", "Isolated vocal booth with mixer.", 3, True, 300),
    ],
}


def seed(cur, ctx):
    counts = {"locations": 0, "equipment_categories": 0}
    cur.execute("SELECT organization_id, type FROM organizations ORDER BY organization_id")
    for org in cur.fetchall():
        cur.execute(
            """
            SELECT user_id FROM users
            WHERE organization_id = %s AND role = 'lab_manager' AND status = 'approved'
            ORDER BY user_id
            """,
            (org["organization_id"],),
        )
        managers = [r["user_id"] for r in cur.fetchall()]
        for i, (name, address, opens, closes) in enumerate(LOCATIONS[org["type"]]):
            cur.execute(
                """
                INSERT INTO locations (organization_id, manager_id, name, address, opening_time, closing_time)
                VALUES (%s, %s, %s, %s, %s, %s)
                """,
                (org["organization_id"], managers[i % len(managers)] if managers else None,
                 name, address, opens, closes),
            )
            counts["locations"] += 1
        for name, desc, hours, training, interval in CATEGORIES[org["type"]]:
            cur.execute(
                """
                INSERT INTO equipment_categories (organization_id, name, description, max_session_hours,
                                                  requires_training, maintenance_interval_hours)
                VALUES (%s, %s, %s, %s, %s, %s)
                """,
                (org["organization_id"], name, desc, hours, training, interval),
            )
            counts["equipment_categories"] += 1
    return counts
