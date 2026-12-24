import os
import re
import sqlite3
from datetime import date
from io import BytesIO
from pathlib import Path

from flask import Flask, Response, abort, g, request
from PIL import Image, ImageOps
from werkzeug.exceptions import HTTPException

HERE = Path(__file__).resolve().parent
app = Flask(__name__, static_folder=HERE.parent / "build", static_url_path="")
app.config.update(
    DATABASE=os.getenv("DIARY_DB", HERE / "diary.sqlite3"),
    MAX_CONTENT_LENGTH=64 * 1024 * 1024,
)


def connection():
    if "db" not in g:
        g.db = sqlite3.connect(app.config["DATABASE"])
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


@app.teardown_appcontext
def disconnect(error):
    if db := g.pop("db", None):
        db.close()


def init_db():
    with app.app_context(), connection() as db:
        db.execute("BEGIN IMMEDIATE")
        if db.execute("PRAGMA user_version").fetchone()[0]:
            return
        db.execute("""
            CREATE TABLE entries (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                date TEXT NOT NULL,
                time TEXT NOT NULL,
                heading TEXT NOT NULL,
                body TEXT NOT NULL
            )
        """)
        db.execute("""
            CREATE TABLE photos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                entry_id INTEGER NOT NULL REFERENCES entries(id) ON DELETE CASCADE,
                position INTEGER NOT NULL,
                data BLOB NOT NULL
            )
        """)
        db.execute("PRAGMA user_version = 1")


@app.get("/")
def home():
    return app.send_static_file("index.html")


@app.before_request
def check_origin():
    if request.method in {"POST", "PUT", "DELETE"} and request.headers.get("X-Daybook") != "1":
        abort(403)


@app.errorhandler(HTTPException)
def error_response(error):
    return {"error": error.description}, error.code


@app.get("/api/entries")
def entries():
    db = connection()
    result = {
        row["id"]: dict(row, photos=[])
        for row in db.execute("SELECT * FROM entries ORDER BY date DESC, time DESC, id DESC")
    }
    for photo in db.execute("SELECT id, entry_id FROM photos ORDER BY position"):
        result[photo["entry_id"]]["photos"].append(photo["id"])
    return list(result.values())


@app.get("/api/photos/<int:photo_id>")
def photo(photo_id):
    row = connection().execute("SELECT data FROM photos WHERE id = ?", (photo_id,)).fetchone()
    if not row:
        abort(404)
    return Response(row["data"], mimetype="image/webp", headers={
        "Cache-Control": "private, max-age=3600",
        "Cross-Origin-Resource-Policy": "same-origin",
    })


def photo_data(upload):
    try:
        with Image.open(upload, formats=["JPEG", "PNG", "WEBP"]) as image:
            if image.width * image.height > 50_000_000:
                abort(400, "Please choose a photo under 50 megapixels.")
            image.thumbnail((2400, 2400))
            result = BytesIO()
            ImageOps.exif_transpose(image).save(result, "WEBP", quality=87)
            return result.getvalue()
    except (OSError, ValueError, Image.DecompressionBombError):
        abort(400, "Couldn’t open a photo. Choose a valid JPEG, PNG or WebP file.")


def entry_fields():
    day, time, heading, body = (
        request.form.get(name, "").strip() for name in ("date", "time", "heading", "body")
    )
    if not re.fullmatch(r"[0-9]{4}(-[0-9]{2}(-[0-9]{2})?)?", day):
        abort(400, "Please enter a year, month or day.")
    try:
        date.fromisoformat(day + "-01" * (2 - day.count("-")))
    except ValueError:
        abort(400, "Please check your date.")
    if time and (len(day) != 10 or not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", time)):
        abort(400, "A time needs a specific day and a valid hour and minute.")
    if not heading or len(heading) > 160:
        abort(400, "Give the entry a heading of up to 160 characters.")
    return day, time, heading, body.replace("\r\n", "\n")


@app.post("/api/entries")
@app.put("/api/entries/<int:entry_id>")
def save(entry_id=None):
    fields = entry_fields()
    # Each position is an existing photo ID or a new file in the multipart form.
    order = request.form.getlist("photos")
    new = {key: photo_data(request.files[key]) for key in order if key in request.files}
    with connection() as db:
        if entry_id is None:
            entry_id = db.execute(
                "INSERT INTO entries (date, time, heading, body) VALUES (?, ?, ?, ?)", fields
            ).lastrowid
        elif not db.execute(
            "UPDATE entries SET date=?, time=?, heading=?, body=? WHERE id=?", (*fields, entry_id)
        ).rowcount:
            abort(404, "This entry no longer exists.")
        old = {str(r[0]) for r in db.execute("SELECT id FROM photos WHERE entry_id=?", (entry_id,))}
        for position, key in enumerate(order):
            if key in new:
                db.execute("INSERT INTO photos (entry_id, position, data) VALUES (?, ?, ?)",
                           (entry_id, position, new.pop(key)))
            elif key in old:
                db.execute("UPDATE photos SET position=? WHERE id=?", (position, key))
                old.remove(key)
            else:
                abort(400, "The photo list has changed. Reopen this entry and try again.")
        db.executemany("DELETE FROM photos WHERE id=?", [(key,) for key in old])
    return {"id": entry_id}


@app.delete("/api/entries/<int:entry_id>")
def delete(entry_id):
    with connection() as db:
        if not db.execute("DELETE FROM entries WHERE id=?", (entry_id,)).rowcount:
            abort(404, "This entry no longer exists.")
    return "", 204


if __name__ == "__main__":
    init_db()
    app.run(host="127.0.0.1", port=43872)
