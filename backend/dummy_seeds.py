from pathlib import Path

PHOTOS = Path(__file__).parent / "dummy_photos"
ENTRIES = [
    ("2024", "", "New hobby", "Started sketching outdoors.", None,
     ("Florence", "Italy", 43.77, 11.25)),
    ("2025-05", "", "Mountain walk", "The peaks were still snowy.", "peaks.webp",
     ("Innsbruck", "Austria", 47.27, 11.39)),
    ("2026-06-21", "20:30", "Sunset", "Watched the sun dip into the sea.", "sunset.webp",
     ("Lisbon", "Portugal", 38.72, -9.14)),
]


def seed(db):
    for day, time, heading, body, photo, place in ENTRIES:
        entry_id = db.execute(
            "INSERT INTO entries (date, time, heading, body) VALUES (?, ?, ?, ?)",
            (day, time, heading, body),
        ).lastrowid
        db.execute(
            "INSERT INTO entry_locations (entry_id, name, country, lat, lng) VALUES (?, ?, ?, ?, ?)",
            (entry_id, *place),
        )
        if photo:
            db.execute(
                "INSERT INTO photos (entry_id, position, data) VALUES (?, 0, ?)",
                (entry_id, (PHOTOS / photo).read_bytes()),
            )
