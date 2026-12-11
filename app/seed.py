"""Sample data for locations and equipment categories (owner: İsmail).

Inserted by sql/seed/catalog.py during `python sql/init_db.py --reset --seed`.
"""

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
