from pathlib import Path

PHOTOS = Path(__file__).parent / "dummy_photos"
ENTRIES = [
    ("2024", "", "New hobby", "Started sketching outdoors.", None),
    ("2025-05", "", "Mountain walk", "The peaks were still snowy.", "peaks.webp"),
    ("2026-06-21", "20:30", "Sunset", "Watched the sun dip into the sea.", "sunset.webp"),
]


def seed(db):
    for day, time, heading, body, photo in ENTRIES:
        entry_id = db.execute(
            "INSERT INTO entries (date, time, heading, body) VALUES (?, ?, ?, ?)",
            (day, time, heading, body),
        ).lastrowid
        if photo:
            db.execute(
                "INSERT INTO photos (entry_id, position, data) VALUES (?, 0, ?)",
                (entry_id, (PHOTOS / photo).read_bytes()),
            )
