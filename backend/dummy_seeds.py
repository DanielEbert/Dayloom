from pathlib import Path

from database import Entry, Photo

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
        entry = Entry(date=day, time=time, heading=heading, body=body)
        entry.location, entry.country, entry.lat, entry.lng = place
        if photo:
            entry.photos.append(Photo(position=0, data=(PHOTOS / photo).read_bytes()))
        db.add(entry)
