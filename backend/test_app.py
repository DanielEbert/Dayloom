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
            {"photos": [str(before[1]["photos"][0])]},
            {"photos": ["a"], "a": (BytesIO(b"no image"), "fake.jpg")},
        ]:
            data = {"date": "2026-01-01", "heading": "Changed", **invalid}
            response = self.client.put(url, data=data, headers=self.headers)
            self.assertEqual(response.status_code, 400)
        self.assertEqual(self.client.delete(url).status_code, 403)
        self.assertEqual(self.entries(), before)
