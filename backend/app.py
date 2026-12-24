import re
from contextlib import asynccontextmanager
from datetime import date
from io import BytesIO
from typing import Annotated, BinaryIO

import uvicorn
from fastapi import APIRouter, Depends, FastAPI, Request, Response
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from PIL import Image, ImageOps
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session, selectinload
from starlette.datastructures import FormData, UploadFile
from starlette.exceptions import HTTPException

from ai import illustrate, suggest_queries, suggest_tags
from database import DATABASE, HERE, Entry, EntryTag, Photo, init_db, make_engine, write_session
from images import download, is_web_url, search_images
from places import search

MAX_CONTENT_LENGTH = 64 * 1024 * 1024
MAX_SUGGESTION_PHOTOS = 6


async def check_origin(request: Request):
    if request.method in {"POST", "PUT", "DELETE"} and request.headers.get("X-Dayloom") != "1":
        raise HTTPException(403)


api = APIRouter(prefix="/api", dependencies=[Depends(check_origin)])


@api.get("/entries")
def entries(request: Request):
    query = (
        select(Entry)
        .options(selectinload(Entry.photos), selectinload(Entry.tags))
        .order_by(Entry.date.desc(), Entry.time.desc(), Entry.id.desc())
    )
    with Session(request.app.state.engine) as db:
        return [
            {
                "id": entry.id, "date": entry.date, "time": entry.time,
                "heading": entry.heading, "body": entry.body,
                "photos": [photo.id for photo in entry.photos],
                "ai_photos": [photo.id for photo in entry.photos if photo.ai],
                "sources": {photo.id: photo.source for photo in entry.photos if photo.source},
                "tags": [tag.name for tag in entry.tags],
                "location": None if entry.location is None else {
                    "name": entry.location, "country": entry.country, "lat": entry.lat, "lng": entry.lng,
                },
            }
            for entry in db.scalars(query)
        ]


@api.get("/places")
def places(q: str = ""):
    return search(q[:120])


@api.get("/photos/{photo_id:int}")
def photo(request: Request, photo_id: int):
    with Session(request.app.state.engine) as db:
        data = db.scalar(select(Photo.data).where(Photo.id == photo_id))
    if data is None:
        raise HTTPException(404)
    return Response(data, media_type="image/webp", headers={
        "Cache-Control": "private, max-age=3600",
        "Cross-Origin-Resource-Policy": "same-origin",
    })


async def entry_form(request: Request):
    # Enforce the total limit even for chunked uploads without Content-Length.
    remaining = MAX_CONTENT_LENGTH
    if int(request.headers.get("content-length", 0)) > remaining:
        raise HTTPException(413)

    async def receive():
        nonlocal remaining
        message = await request.receive()
        remaining -= len(message.get("body", b""))
        if remaining < 0:
            raise HTTPException(413)
        return message

    async with Request(request.scope, receive).form(max_part_size=MAX_CONTENT_LENGTH) as form:
        yield form


EntryForm = Annotated[FormData, Depends(entry_form)]


def photo_data(file: BinaryIO, size=2400):
    try:
        with Image.open(file, formats=["JPEG", "PNG", "WEBP"]) as image:
            if image.width * image.height > 50_000_000:
                raise HTTPException(400, "Please choose a photo under 50 megapixels.")
            image.thumbnail((size, size))
            result = BytesIO()
            ImageOps.exif_transpose(image).save(result, "WEBP", quality=87)
            return result.getvalue()
    except (OSError, ValueError, Image.DecompressionBombError):
        raise HTTPException(400, "Couldn’t open a photo. Choose a valid JPEG, PNG or WebP file.")


def entry_fields(form: FormData):
    day, time, heading, body = (
        form.get(name, "").strip() for name in ("date", "time", "heading", "body")
    )
    if not re.fullmatch(r"[0-9]{4}(-[0-9]{2}(-[0-9]{2})?)?", day):
        raise HTTPException(400, "Please enter a year, month or day.")
    try:
        date.fromisoformat(day + "-01" * (2 - day.count("-")))
    except ValueError:
        raise HTTPException(400, "Please check your date.")
    if time and (len(day) != 10 or not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", time)):
        raise HTTPException(400, "A time needs a specific day and a valid hour and minute.")
    if not heading or len(heading) > 160:
        raise HTTPException(400, "Give the entry a heading of up to 160 characters.")
    return day, time, heading, body.replace("\r\n", "\n")


def location_fields(form: FormData):
    name = form["location"].strip()
    if not name:
        return None, None, None, None
    country = form.get("country", "").strip()
    try:
        lat, lng = float(form["lat"]), float(form["lng"])
    except (KeyError, ValueError):
        raise HTTPException(400, "Please choose a valid location.")
    if len(name) > 120 or len(country) > 100 or not -90 <= lat <= 90 or not -180 <= lng <= 180:
        raise HTTPException(400, "Please choose a valid location.")
    return name, country, lat, lng


@api.post("/entries")
def create(request: Request, form: EntryForm):
    return save(request, form)


@api.put("/entries/{entry_id:int}")
def update(request: Request, form: EntryForm, entry_id: int):
    return save(request, form, entry_id)


def save(request: Request, data: FormData, entry_id: int | None = None):
    form = FormData((k, v) for k, v in data.multi_items() if isinstance(v, str))
    fields = entry_fields(form)
    tags = {}
    for value in form.getlist("tags"):
        name = " ".join(value.split())
        if len(name) > 50:
            raise HTTPException(400, "Keep each tag to 50 characters or fewer.")
        if name:
            tags.setdefault(name.lower(), name)

    # Each position is an existing photo ID or a new file in the multipart form.
    order = form.getlist("photos")
    ai = set(form.getlist("ai"))
    sources = {key: source for key in order if (source := form.get(f"source-{key}"))}
    if not all(map(is_web_url, sources.values())):
        raise HTTPException(400, "An image has an invalid source link. Remove it and try again.")
    new = {key: photo_data(file.file) for key in order if isinstance(file := data.get(key), UploadFile)}
    with write_session(request.app.state.engine) as db:
        if entry_id is None:
            entry = Entry()
            db.add(entry)
        else:
            entry = db.get(Entry, entry_id)
            if entry is None:
                raise HTTPException(404, "This entry no longer exists.")
        entry.date, entry.time, entry.heading, entry.body = fields
        if "location" in form:
            entry.location, entry.country, entry.lat, entry.lng = location_fields(form)

        if tags:
            # Reuse the spelling already displayed elsewhere in the diary.
            for name in db.scalars(select(EntryTag.name).distinct()):
                if name.lower() in tags:
                    tags[name.lower()] = name
        entry.tags = [EntryTag(position=i, name=name) for i, name in enumerate(tags.values())]

        old = {str(photo.id): photo for photo in entry.photos}
        photos = []
        for position, key in enumerate(order):
            if key in new:
                item = Photo(data=new.pop(key), ai=key in ai, source=sources.get(key))
            elif key in old:
                item = old.pop(key)
            else:
                raise HTTPException(400, "The photo list has changed. Reopen this entry and try again.")
            item.position = position
            photos.append(item)
        entry.photos = photos
        db.flush()
        return {"id": entry.id}


def draft_fields(form: FormData):
    # Drafts may be incomplete, so skip the checks that apply when saving.
    fields = ("heading", "body", "date", "time", "location", "country")
    return {name: value[:20_000] for name in fields if (value := form.get(name, "").strip())}


def described_draft(form: EntryForm):
    entry = draft_fields(form)
    if not any(entry.get(name) for name in ("heading", "body", "location")):
        raise HTTPException(400, "Add some text or a location first.")
    return entry


DescribedDraft = Annotated[dict, Depends(described_draft)]


@api.post("/images/generate")
def generate_image(entry: DescribedDraft):
    return Response(illustrate(entry), media_type="image/png")


@api.post("/images/queries")
def image_queries(entry: DescribedDraft):
    return {"queries": suggest_queries(entry)}


@api.post("/images/search")
def image_search(form: EntryForm):
    query, page = " ".join(form.get("q", "").split())[:200], form.get("page", "1")
    if not query:
        raise HTTPException(400, "Enter something to search for.")
    if not re.fullmatch(r"[1-9][0-9]?", page):
        raise HTTPException(400, "Please search again.")
    return {"images": search_images(query, int(page))}


@api.post("/images/import")
def import_image(form: EntryForm):
    return Response(photo_data(BytesIO(download(form.get("url", "")))), media_type="image/webp")


@api.post("/tags/suggest")
def suggest(request: Request, form: EntryForm):
    entry = draft_fields(form)
    order = form.getlist("photos")[:MAX_SUGGESTION_PHOTOS]
    with Session(request.app.state.engine) as db:
        existing = list(db.scalars(
            select(EntryTag.name).group_by(EntryTag.name).order_by(func.count().desc(), EntryTag.name)
        ))
        saved = [int(key) for key in order if key.isdecimal()]
        files = {str(id): BytesIO(data) for id, data in db.execute(
            select(Photo.id, Photo.data).where(Photo.id.in_(saved))
        )}
    files |= {key: file.file for key in order if isinstance(file := form.get(key), UploadFile)}
    photos = [photo_data(files[key], 512) for key in order if key in files]
    if not photos and not any(entry.get(name) for name in ("heading", "body", "location")):
        raise HTTPException(400, "Add some text, a location or a photo first.")
    return {"tags": suggest_tags(entry, photos, existing, form.getlist("tags"))}


@api.delete("/entries/{entry_id:int}", status_code=204)
def remove(request: Request, entry_id: int):
    with write_session(request.app.state.engine) as db:
        if not db.execute(delete(Entry).where(Entry.id == entry_id)).rowcount:
            raise HTTPException(404, "This entry no longer exists.")


def create_app(database=DATABASE):
    @asynccontextmanager
    async def lifespan(app):
        app.state.engine = make_engine(database)
        try:
            init_db(app.state.engine)
            yield
        finally:
            app.state.engine.dispose()

    app = FastAPI(title="Dayloom", lifespan=lifespan)

    @app.exception_handler(HTTPException)
    async def error_response(request, error):
        return JSONResponse({"error": error.detail}, status_code=error.status_code, headers=error.headers)

    app.include_router(api)
    build = HERE.parent / "build"
    if build.is_dir():
        app.mount("/", StaticFiles(directory=build, html=True))
    return app


app = create_app()

if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=43872)
