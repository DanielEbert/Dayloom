import sqlite3
import tempfile
import unittest
from io import BytesIO
from pathlib import Path

from PIL import Image

from app import app, init_db
from dummy_seeds import seed
from seed_db import seed_db


def upload(color):
    buffer = BytesIO()
    Image.new("RGB", (18, 12), color).save(buffer, "PNG")
    buffer.seek(0)
    return buffer, "sample.png"


class DiaryTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        app.config.update(TESTING=True, DATABASE=Path(directory.name) / "test.sqlite3")
        self.client = app.test_client()
        self.headers = {"X-Daybook": "1"}

    def entries(self):
        return self.client.get("/api/entries").json

    def test_seed_dates_and_restart(self):
        init_db()
        self.assertEqual(self.entries(), [])
        self.assertTrue(seed_db(seed))
        self.assertFalse(seed_db(seed))
        entries = self.entries()
        self.assertEqual([e["date"] for e in entries], ["2026-06-21", "2025-05", "2024"])
        self.assertEqual(entries[0]["time"], "20:30")
        for entry in entries[:2]:
            photo = self.client.get(f"/api/photos/{entry['photos'][0]}")
            self.assertEqual(Image.open(BytesIO(photo.data)).format, "WEBP")
        for entry in entries:
            response = self.client.delete(f"/api/entries/{entry['id']}", headers=self.headers)
            self.assertEqual(response.status_code, 204)
        init_db()
        self.assertEqual(self.entries(), [])

    def test_upgrade_and_tags(self):
        self.assertTrue(seed_db(seed))
        before = self.entries()
        with sqlite3.connect(app.config["DATABASE"]) as db:
            db.execute("DROP TABLE entry_tags")
            db.execute("PRAGMA user_version = 1")
        init_db()
        self.assertEqual(self.entries(), before)
        data = {"date": "2027", "heading": "Trip", "tags": [" Travel ", "travel", " ", "New  York"]}
        result = self.client.post("/api/entries", data=data, headers=self.headers)
        url = f"/api/entries/{result.json['id']}"
        init_db()
        self.assertEqual(self.entries()[0]["tags"], ["Travel", "New York"])
        data["tags"] = ["TRAVEL"]
        self.client.post("/api/entries", data=data, headers=self.headers)
        self.assertEqual(self.entries()[0]["tags"], ["Travel"])
        data["tags"] = ["Friends"]
        self.client.put(url, data=data, headers=self.headers)
        self.assertEqual(self.entries()[1]["tags"], ["Friends"])
        data["tags"] = []
        self.client.put(url, data=data, headers=self.headers)
        self.assertEqual(self.entries()[1]["tags"], [])

    def test_locations_are_optional_and_explicit(self):
        init_db()
        data = {"date": "2026", "heading": "Paris", "body": "Visited London", "tags": ["Rome"]}
        result = self.client.post("/api/entries", data=data, headers=self.headers)
        url = f"/api/entries/{result.json['id']}"
        self.assertIsNone(self.entries()[0]["location"])
        self.assertNotIn("suggested", self.entries()[0])

        # Version 2 diaries already have tags, but no location table.
        with sqlite3.connect(app.config["DATABASE"]) as db:
            db.execute("DROP TABLE entry_locations")
            db.execute("PRAGMA user_version = 2")
        init_db()
        self.assertEqual(self.entries()[0]["tags"], ["Rome"])
        self.assertIsNone(self.entries()[0]["location"])

        place = {"location": "Tokyo", "country": "Japan", "lat": 35.68, "lng": 139.69}
        self.client.put(url, data={**data, **place}, headers=self.headers)
        init_db()
        self.client.put(url, data=data, headers=self.headers)
        self.assertEqual(self.entries()[0]["location"], {
            "name": "Tokyo", "country": "Japan", "lat": 35.68, "lng": 139.69
        })
        self.client.put(url, data={**data, "location": ""}, headers=self.headers)
        self.assertIsNone(self.entries()[0]["location"])

        self.client.post("/api/entries", data={**data, **place, "lat": "0", "lng": "0"},
                         headers=self.headers)
        self.assertEqual(self.entries()[0]["location"]["lat"], 0)
        self.client.delete(f"/api/entries/{self.entries()[0]['id']}", headers=self.headers)
        with sqlite3.connect(app.config["DATABASE"]) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM entry_locations").fetchone()[0], 0)

    def test_local_city_lookup(self):
        found = self.client.get("/api/places", query_string={"q": "zurich, swit"}).json
        self.assertEqual(found[0]["name"], "Zürich")
        self.assertEqual(found[0]["country"], "Switzerland")
        self.assertEqual(self.client.get("/api/places?q=Paris").json[0]["country"], "France")
        self.assertEqual(self.client.get("/api/places?q=").json, [])

    def test_create_update_and_delete(self):
        init_db()
        data = {"date": "2027", "heading": "Übung", "body": "Hello\r\nworld",
                "photos": ["a", "b"], "a": upload("blue"), "b": upload("red")}
        response = self.client.post("/api/entries", data=data, headers=self.headers)
        url = f"/api/entries/{response.json['id']}"
        entry = self.entries()[0]
        self.assertEqual(entry["heading"], "Übung")
        self.assertEqual(entry["date"], "2027")
        self.assertEqual(entry["body"], "Hello\nworld")
        a, b = entry["photos"]
        photo = self.client.get(f"/api/photos/{a}")
        self.assertEqual(photo.content_type, "image/webp")
        self.assertEqual(Image.open(BytesIO(photo.data)).size, (18, 12))

        edit = {"date": "2027-01", "heading": "Updated", "photos": [str(b), str(a)]}
        self.assertEqual(self.client.put(url, data=edit, headers=self.headers).status_code, 200)
        self.assertEqual(self.entries()[0]["photos"], [b, a])
        edit["photos"] = [str(a)]
        self.client.put(url, data=edit, headers=self.headers)
        self.assertEqual(self.client.get(f"/api/photos/{b}").status_code, 404)
        self.client.delete(url, headers=self.headers)
        self.assertEqual(self.client.get(f"/api/photos/{a}").status_code, 404)
        self.assertEqual(self.entries(), [])

    def test_invalid_changes_are_atomic(self):
        self.assertTrue(seed_db(seed))
        before = self.entries()
        entry = before[0]
        url = f"/api/entries/{entry['id']}"
        for invalid in [
            {"date": "2025-02-29"},
            {"date": "2025-00"},
            {"date": "2024", "time": "10:00"},
            {"heading": "  "},
            {"tags": ["a" * 51]},
            {"location": "Missing coordinates"},
            {"location": "Invalid", "lat": "NaN", "lng": "0"},
            {"location": "Invalid", "lat": "91", "lng": "90"},
            {"location": "Invalid", "lat": "0", "lng": "-181"},
            {"location": "Valid", "lat": "0", "lng": "-180", "photos": ["invalid"]},
            {"photos": [str(before[1]["photos"][0])]},
            {"photos": ["a"], "a": (BytesIO(b"no image"), "fake.jpg")},
        ]:
            data = {"date": "2026-01-01", "heading": "Changed", **invalid}
            response = self.client.put(url, data=data, headers=self.headers)
            self.assertEqual(response.status_code, 400)
        self.assertEqual(self.client.delete(url).status_code, 403)
        self.assertEqual(self.entries(), before)
