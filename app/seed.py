import click

from app.db import get_db

# One group per organization: university lab, maker space, creative studio.
LOCATIONS = [
    [  # (name, address, opening, closing)
        ("Electronics Lab", "Faculty of Engineering, Room B-104", "08:30", "18:00"),
        ("Fabrication Lab", "Faculty of Engineering, Room B-012", "09:00", "17:00"),
        ("Imaging Room", "Faculty of Arts, Room 2.05", "09:00", "19:00"),
    ],
    [
        ("Workshop Floor", "Maker Hub, Ground Floor", "10:00", "22:00"),
        ("3D Print Room", "Maker Hub, Room 1", "10:00", "20:00"),
        ("Laser Corner", "Maker Hub, Room 3", "12:00", "21:00"),
    ],
    [
        ("Photo Studio", "Studio Block, Floor 1", "09:00", "21:00"),
        ("Audio Suite", "Studio Block, Floor 2", "10:00", "23:00"),
    ],
]

CATEGORIES = [
    [  # (name, description, max_session_hours, requires_training, interval)
        ("Oscilloscope", "Bench oscilloscopes for signal analysis.", 4, False, 500),
        ("Soldering Station", "Temperature-controlled stations.", 3, False, None),
        ("3D Printer (FDM)", "Filament printers for prototyping.", 6, False, 200),
        ("Laser Cutter", "CO2 laser for wood and acrylic.", 2, True, 100),
        ("Multimeter Kit", "Handheld measurement kits.", 8, False, None),
    ],
    [
        ("CNC Router", "Three-axis router for wood and plastics.", 3, True, 80),
        ("Laser Cutter", "Shared laser cutter for members.", 2, True, 100),
        ("Vinyl Cutter", "Sticker and stencil cutting.", 4, False, 300),
        ("Sewing Machine", "Textile workstation.", 4, False, None),
        ("3D Printer (Resin)", "Resin printers for detailed parts.", 8, True, 150),
    ],
    [
        ("DSLR Camera", "Cameras with lens kits.", 8, False, 300),
        ("Studio Lighting Kit", "Strobes and softboxes.", 6, False, None),
        ("Audio Recorder", "Portable field recorders.", 8, False, 400),
        ("Mixing Console", "Analog mixing desk.", 4, True, 150),
        ("Green Screen Booth", "Chroma key booth with lighting.", 4, False, None),
    ],
]


@click.command("seed-my-tables")
def seed_command():
    db = get_db()
    with db.cursor() as cur:
        cur.execute("SELECT organization_id FROM organizations ORDER BY organization_id")
        org_ids = [r["organization_id"] for r in cur.fetchall()]

        for org_id, locs, cats in zip(org_ids, LOCATIONS, CATEGORIES):
            cur.execute(
                """SELECT user_id FROM users
                   WHERE organization_id = %s AND role = 'lab_manager'
                   ORDER BY user_id""",
                (org_id,),
            )
            managers = [r["user_id"] for r in cur.fetchall()]

            for i, (name, address, opening, closing) in enumerate(locs):
                manager = managers[i % len(managers)] if managers else None
                cur.execute(
                    """INSERT INTO locations
                         (organization_id, manager_id, name, address,
                          opening_time, closing_time)
                       VALUES (%s, %s, %s, %s, %s, %s)
                       ON CONFLICT (organization_id, name) DO NOTHING""",
                    (org_id, manager, name, address, opening, closing),
                )

            for name, desc, hours, training, interval in cats:
                cur.execute(
                    """INSERT INTO equipment_categories
                         (organization_id, name, description,
                          max_session_hours, requires_training,
                          maintenance_interval_hours)
                       VALUES (%s, %s, %s, %s, %s, %s)
                       ON CONFLICT (organization_id, name) DO NOTHING""",
                    (org_id, name, desc, hours, training, interval),
                )
    db.commit()
    click.echo(f"Seeded {len(org_ids[:3])} organization(s).")