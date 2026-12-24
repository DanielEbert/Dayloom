import sqlite3
import tempfile
import unittest
from contextlib import closing
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

from alembic import command
from alembic.migration import MigrationContext
from alembic.operations import Operations
from fastapi.testclient import TestClient
from PIL import Image

from app import create_app
from database import alembic_config, init_db, make_engine
from seed.dummy_seeds import seed
from seed.seed_db import seed_db


def upload(color):
    buffer = BytesIO()
    Image.new("RGB", (18, 12), color).save(buffer, "PNG")
    return "sample.png", buffer.getvalue(), "image/png"


class DatabaseTest(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.path = Path(directory) / "test.sqlite3"


class MigrationTest(DatabaseTest):
    def setUp(self):
        super().setUp()
        self.engine = make_engine(self.path)
        self.addCleanup(self.engine.dispose)

    def test_migrations_match_models(self):
        init_db(self.engine)
        command.check(alembic_config(self.engine))

    def test_table_rebuild_keeps_photos(self):
        self.assertTrue(seed_db(seed, self.path))
        with self.engine.execution_options(write=True, foreign_keys=False).begin() as connection:
            operations = Operations(MigrationContext.configure(connection))
            with operations.batch_alter_table("entries", recreate="always"):
                pass
        with self.engine.connect() as connection:
            count = connection.exec_driver_sql("SELECT COUNT(*) FROM photos").scalar_one()
            self.assertEqual(count, 2)
            self.assertEqual(connection.exec_driver_sql("PRAGMA foreign_keys").scalar_one(), 1)


class DiaryTest(DatabaseTest):
    def setUp(self):
        super().setUp()
        self.client = self.enterContext(TestClient(create_app(self.path)))
        self.headers = {"X-Dayloom": "1"}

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
