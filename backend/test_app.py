import sqlite3
import tempfile
import unittest
from contextlib import closing
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy.exc import IntegrityError

from app import create_app
from database import init_db, make_engine
from dummy_seeds import seed
from seed_db import seed_db


def upload(color):
    buffer = BytesIO()
    Image.new("RGB", (18, 12), color).save(buffer, "PNG")
    return "sample.png", buffer.getvalue(), "image/png"


class DatabaseTest(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.path = Path(directory) / "test.sqlite3"


class MigrationTest(DatabaseTest):
    def legacy_diary(self, version):
        db = self.enterContext(closing(sqlite3.connect(self.path)))
        db.executescript("""
            CREATE TABLE entries (
                id INTEGER PRIMARY KEY AUTOINCREMENT, date TEXT NOT NULL, time TEXT NOT NULL,
                heading TEXT NOT NULL, body TEXT NOT NULL
            );
            CREATE TABLE photos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                entry_id INTEGER NOT NULL REFERENCES entries(id) ON DELETE CASCADE,
                position INTEGER NOT NULL, data BLOB NOT NULL
            );
            INSERT INTO entries VALUES (1, '2026', '', 'Trip', 'Notes'), (2, '2025', '', 'Home', '');
            INSERT INTO photos VALUES (7, 1, 0, X'1234');
            INSERT INTO entries VALUES (9, '2027', '', 'Deleted', '');
            DELETE FROM entries WHERE id = 9;
        """)
        if version >= 2:
            db.executescript("""
                CREATE TABLE entry_tags (
                    entry_id INTEGER NOT NULL REFERENCES entries(id) ON DELETE CASCADE,
                    position INTEGER NOT NULL, name TEXT NOT NULL, PRIMARY KEY (entry_id, position)
                );
                INSERT INTO entry_tags VALUES (1, 0, 'Travel');
            """)
        if version >= 3:
            db.executescript("""
                CREATE TABLE entry_locations (
                    entry_id INTEGER PRIMARY KEY REFERENCES entries(id) ON DELETE CASCADE,
                    name TEXT, country TEXT, lat REAL, lng REAL
                );
                INSERT INTO entry_locations VALUES (1, 'Tokyo', 'Japan', 35.68, 139.69);
            """)
        db.execute(f"PRAGMA user_version = {version}")
        return db

    def check_upgrade(self, version):
        db = self.legacy_diary(version)
        with TestClient(create_app(self.path)) as client:
            trip, home = client.get("/api/entries").json()
            self.assertEqual(trip["tags"], ["Travel"] if version >= 2 else [])
            self.assertEqual(trip["location"], {
                "name": "Tokyo", "country": "Japan", "lat": 35.68, "lng": 139.69
            } if version >= 3 else None)
            self.assertIsNone(home["location"])
            self.assertEqual(trip["photos"], [7])
            self.assertEqual(client.get("/api/photos/7").content, b"\x12\x34")
            init_db(client.app.state.engine)
            self.assertEqual(client.get("/api/entries").json(), [trip, home])
        self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 4)
        self.assertFalse(db.execute("PRAGMA table_info(entry_locations)").fetchall())
        self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])
        self.assertEqual(db.execute("SELECT seq FROM sqlite_sequence WHERE name='entries'").fetchone()[0], 9)
        index = db.execute("PRAGMA index_info(ix_photos_entry_position)")
        self.assertEqual([row[2] for row in index], ["entry_id", "position"])

    def test_version_1(self):
        self.check_upgrade(1)

    def test_version_2(self):
        self.check_upgrade(2)

    def test_version_3(self):
        self.check_upgrade(3)

    def test_failed_migration_rolls_back(self):
        db = self.legacy_diary(3)
        db.execute("UPDATE entry_locations SET lng=NULL")
        db.commit()
        engine = make_engine(self.path)
        self.addCleanup(engine.dispose)
        with self.assertRaises(IntegrityError):
            init_db(engine)
        self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 3)
        self.assertEqual(len(db.execute("PRAGMA table_info(entries)").fetchall()), 5)
        self.assertEqual(db.execute("SELECT name FROM entry_locations").fetchone()[0], "Tokyo")


class DiaryTest(DatabaseTest):
    def setUp(self):
        super().setUp()
        self.client = self.enterContext(TestClient(create_app(self.path)))
        self.headers = {"X-Daybook": "1"}

    def entries(self):
        return self.client.get("/api/entries").json()

    def test_seed_dates_and_restart(self):
        self.assertEqual(self.entries(), [])
        self.assertTrue(seed_db(seed, self.path))
        self.assertFalse(seed_db(seed, self.path))
        entries = self.entries()
        self.assertEqual([e["date"] for e in entries], ["2026-06-21", "2025-05", "2024"])
        self.assertEqual(entries[0]["time"], "20:30")
        for entry in entries[:2]:
            photo = self.client.get(f"/api/photos/{entry['photos'][0]}")
            self.assertEqual(Image.open(BytesIO(photo.content)).format, "WEBP")
        for entry in entries:
            response = self.client.delete(f"/api/entries/{entry['id']}", headers=self.headers)
            self.assertEqual(response.status_code, 204)
        init_db(self.client.app.state.engine)
        self.assertEqual(self.entries(), [])

    def test_tags(self):
        data = {"date": "2027", "heading": "Trip", "tags": [" Travel ", "travel", " ", "New  York"]}
        result = self.client.post("/api/entries", data=data, headers=self.headers)
        url = f"/api/entries/{result.json()['id']}"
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
        data = {"date": "2026", "heading": "Paris", "body": "Visited London", "tags": ["Rome"]}
        result = self.client.post("/api/entries", data=data, headers=self.headers)
        url = f"/api/entries/{result.json()['id']}"
        self.assertIsNone(self.entries()[0]["location"])
        self.assertNotIn("suggested", self.entries()[0])

        place = {"location": "Tokyo", "country": "Japan", "lat": 35.68, "lng": 139.69}
        self.client.put(url, data={**data, **place}, headers=self.headers)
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
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(db.execute("SELECT location, country, lat, lng FROM entries").fetchall(),
                             [(None, None, None, None)])
            self.assertEqual(db.execute("SELECT COUNT(*) FROM entry_tags").fetchone()[0], 1)
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("UPDATE entries SET location='Incomplete'")
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("UPDATE entries SET location='Invalid', country='', lat=91, lng=0")

    def test_local_city_lookup(self):
        found = self.client.get("/api/places", params={"q": "zurich, swit"}).json()
        self.assertEqual(found[0]["name"], "Zürich")
        self.assertEqual(found[0]["country"], "Switzerland")
        self.assertEqual(self.client.get("/api/places?q=Paris").json()[0]["country"], "France")
        self.assertEqual(self.client.get("/api/places?q=").json(), [])

    def test_create_update_and_delete(self):
        data = {"date": "2027", "heading": "Übung", "body": "Hello\r\nworld",
                "photos": ["a", "b"]}
        files = {"a": upload("blue"), "b": upload("red")}
        response = self.client.post("/api/entries", data=data, files=files, headers=self.headers)
        url = f"/api/entries/{response.json()['id']}"
        entry = self.entries()[0]
        self.assertEqual(entry["heading"], "Übung")
        self.assertEqual(entry["date"], "2027")
        self.assertEqual(entry["body"], "Hello\nworld")
        a, b = entry["photos"]
        photo = self.client.get(f"/api/photos/{a}")
        self.assertEqual(photo.headers["content-type"], "image/webp")
        self.assertEqual(photo.headers["cache-control"], "private, max-age=3600")
        self.assertEqual(Image.open(BytesIO(photo.content)).size, (18, 12))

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
        self.assertTrue(seed_db(seed, self.path))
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
            {"photos": ["a"], "files": {"a": ("fake.jpg", b"no image")}},
        ]:
            files = invalid.pop("files", None)
            data = {"date": "2026-01-01", "heading": "Changed", **invalid}
            response = self.client.put(url, data=data, files=files, headers=self.headers)
            self.assertEqual(response.status_code, 400)
            self.assertIn("error", response.json())
        self.assertEqual(self.client.delete(url).status_code, 403)
        self.assertEqual(self.entries(), before)

    def test_upload_limit(self):
        with patch("app.MAX_CONTENT_LENGTH", 10):
            for content in [b"date=2026&heading=Trip", iter([b"date=2026", b"&heading=Trip"])]:
                response = self.client.post("/api/entries", content=content, headers={
                    **self.headers, "content-type": "application/x-www-form-urlencoded",
                })
                self.assertEqual(response.status_code, 413)
        self.assertEqual(self.entries(), [])
