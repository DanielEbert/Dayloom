import json
import sqlite3
import tempfile
import unittest
from base64 import b64encode
from contextlib import closing, nullcontext
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

import httpx2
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

    def test_existing_photos_are_not_marked_as_ai(self):
        config = alembic_config(self.engine)
        command.upgrade(config, "0001")
        with self.engine.execution_options(write=True).begin() as connection:
            connection.exec_driver_sql("INSERT INTO entries (id, date, time, heading, body) VALUES (1, '2026', '', 'Trip', '')")
            connection.exec_driver_sql("INSERT INTO photos (entry_id, position, data) VALUES (1, 0, x'00')")
        init_db(self.engine)
        with self.engine.connect() as connection:
            self.assertEqual(connection.exec_driver_sql("SELECT data, ai FROM photos").fetchall(), [(b"\0", 0)])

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

    def suggest(self, reply, data, files=None, key="test-key", url="/api/tags/suggest"):
        with (
            patch.dict("os.environ", {"OPENROUTER_API_KEY": key, "OPENROUTER_MODEL": ""}),
            patch("ai.httpx2.post", side_effect=[reply]) as post,
        ):
            response = self.client.post(url, data=data, files=files, headers=self.headers)
        return response, post

    @staticmethod
    def reply(status=200, content=None):
        return httpx2.Response(status, request=httpx2.Request("POST", "https://openrouter.ai"),
                               json={"choices": [{"message": {"content": content}}]})

    def test_suggest_tags_for_draft(self):
        self.client.post("/api/entries", data={"date": "2026", "heading": "Trip", "tags": ["Travel", "Family"],
                         "photos": ["a"]}, files={"a": upload("blue")}, headers=self.headers)
        before = self.entries()
        names = ["travel", "#Lake", "FAMILY", "lake", " ", "a" * 51, *"123456"]
        response, post = self.suggest(
            self.reply(content=json.dumps({"tags": names})),
            {"date": "2026-06", "body": "Am See", "location": "Luzern", "country": "Switzerland",
             "tags": ["family"], "photos": [str(before[0]["photos"][0]), "new-1", "999"]},
            {"new-1": upload("red")},
        )
        self.assertEqual(response.json(), {"tags": ["Travel", "Lake", "1", "2", "3", "4"]})
        payload = post.call_args.kwargs["json"]
        self.assertEqual(payload["model"], "openai/gpt-6.2-sol")
        text, *images = payload["messages"][1]["content"]
        self.assertEqual(json.loads(text["text"]), {
            "body": "Am See", "date": "2026-06", "location": "Luzern", "country": "Switzerland",
            "selected_tags": ["family"], "existing_tags": ["Family", "Travel"],
        })
        self.assertEqual(len(images), 2)
        self.assertEqual(self.entries(), before)

    def test_suggest_tags_errors(self):
        draft = {"date": "2026", "heading": "Trip"}
        for reply, status in [
            (self.reply(401), 502), (self.reply(500), 502), (self.reply(content="no json"), 502),
            (self.reply(content=None), 502), (self.reply(content='{"tags": [1]}'), 502),
            (httpx2.ReadTimeout("slow"), 504), (httpx2.ConnectError("offline"), 502),
        ]:
            with self.assertLogs("uvicorn.error") if status == 502 else nullcontext():
                response, _ = self.suggest(reply, draft)
            self.assertEqual(response.status_code, status)
            self.assertIn("error", response.json())
        for data, key, status in [(draft, "", 503), ({"date": "2026"}, "test-key", 400)]:
            response, post = self.suggest(self.reply(), data, key=key)
            self.assertEqual(response.status_code, status)
            post.assert_not_called()

    def test_illustration(self):
        url = "/api/images/generate"
        image = upload("green")[1]
        reply = httpx2.Response(200, request=httpx2.Request("POST", "https://openrouter.ai"),
                                json={"data": [{"b64_json": b64encode(image).decode()}]})
        draft = {"date": "2026", "heading": "Trip", "body": "A photo", "location": "Rome", "country": "Italy"}
        response, post = self.suggest(reply, draft, url=url)
        self.assertEqual((response.content, response.headers["content-type"]), (image, "image/png"))
        payload = post.call_args.kwargs["json"]
        self.assertIn("never a photograph", payload["prompt"])
        self.assertTrue(payload["prompt"].endswith("Date: 2026\nPlace: Rome, Italy\nTrip\nA photo"))
        self.assertNotIn("input_references", payload)

        with self.assertLogs("uvicorn.error"):
            self.assertEqual(self.suggest(self.reply(), draft, url=url)[0].status_code, 502)
        response, post = self.suggest(reply, {"date": "2026"}, url=url)
        self.assertEqual(response.status_code, 400)
        post.assert_not_called()

    def test_ai_label_is_kept(self):
        data = {"date": "2026", "heading": "Trip", "photos": ["a", "b"], "ai": ["b"]}
        files = {"a": upload("blue"), "b": upload("red")}
        result = self.client.post("/api/entries", data=data, files=files, headers=self.headers)
        a, b = self.entries()[0]["photos"]
        self.assertEqual(self.entries()[0]["ai_photos"], [b])
        # Neither reordering nor a missing or wrong flag relabels a saved photo.
        edit = {"date": "2026", "heading": "Trip", "photos": [str(b), str(a)], "ai": [str(a)]}
        self.client.put(f"/api/entries/{result.json()['id']}", data=edit, headers=self.headers)
        self.assertEqual(self.entries()[0]["photos"], [b, a])
        self.assertEqual(self.entries()[0]["ai_photos"], [b])
