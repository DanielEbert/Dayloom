# Dayloom

![Dayloom timeline showing Lake Lucerne and Heidelberg](docs/screenshots/timeline.jpg)

![Lake Lucerne entry showing Chapel Bridge and the Water Tower](docs/screenshots/lake-lucerne.jpg)

A personal diary with a SvelteKit frontend and a local FastAPI backend. SQLAlchemy 2 stores entries and photos together in SQLite.

## Run

Use Node.js 22.12+ and [uv](https://docs.astral.sh/uv/). uv manages Python (3.11+) and the backend dependencies.

```sh
npm ci
npm run dev
```

Open [localhost:43871](http://localhost:43871). Vite proxies `/api` to FastAPI on port 43872. To use the built app, stop the dev command, run `npm run build`, then `npm start` and open [127.0.0.1:43872](http://127.0.0.1:43872).

## Browse and write

- Hover briefly to preview an entry. Scroll or move outside to dismiss it. Click or tap an entry to keep it open. Use the arrow keys or swipe to browse photos, and select the main photo for its full frame.
- Jump between years using the desktop scale, switch to compact view for short notes, or search with **⌘K / Ctrl+K**.
- In **Map**, hover, focus, or tap a circle to preview it. Select the preview to read an entry or explore a numbered group. The entry count at the bottom opens the full list. Use **World view** to zoom out and **Fit entries** to return. You can also drag, pinch, scroll, or focus the map and use the arrow and +/− keys.
- To pin an entry, select a city in the editor or enter `latitude, longitude` and select the coordinates. **Without location** lists entries you can place. Only saved locations appear on the map.
- Follow the trail from each year’s flag. Select a date or marker to open its entry.
- Choose **Day**, **Month**, or **Year** in the editor. Orange markers indicate days, green markers indicate months, and gold markers indicate years. Empty stretches of time are compressed.
- Choose the **…** menu to edit or delete. Drop photos into the editor, paste an image from the clipboard, or use **Add photos**. Select a thumbnail to view the full photo, or **Set cover** to make it the cover. JPEG, PNG, and WebP uploads are saved as WebP copies up to 2,400 pixels on the long edge. Keep your original files separately.

## Seed an empty diary (optional)

New diaries start empty. The app never seeds on startup. To add three fictional entries and two sample images, run this from the project root:

```sh
uv run --directory backend python -m seed.seed_db
```

To use your local `backend/seed/seed.py` and `backend/seed/photos/` instead, run:

```sh
uv run --directory backend python -m seed.seed_db --private
```

Both commands create the database if needed and refuse to add data if any entries already exist. They use the same `DIARY_DB` setting as the app. Refresh the page if the diary is already open.

## Data and privacy

Git ignores `backend/seed/seed.py`, `backend/seed/photos/`, and the default SQLite database. The fictional entries in `backend/seed/dummy_seeds.py` and images in `backend/seed/dummy_photos/` are included in the repository.

This single-user app has no login or database encryption. Keep the servers on loopback.

To back up the diary, stop the server and copy `backend/data/diary.sqlite3`. Set `DIARY_DB` to an absolute path to use a different file.

The `entries` table stores a heading, body, date (`YYYY`, `YYYY-MM`, or `YYYY-MM-DD`), optional local time, and an optional place (`location`, `country`, `lat`, `lng`). The four place fields are either all present or all `NULL`. Each `photos` row holds a WebP image and its position within an entry. The `entry_tags` table stores ordered tags. Deleting an entry removes its photos and tags.

### Schema changes

[Alembic](https://alembic.sqlalchemy.org/) manages the schema. The app and the seed command apply pending migrations automatically. After changing the models in `backend/database.py`, generate a migration and review it before restarting the app:

```sh
uv run --directory backend alembic revision --autogenerate -m "describe the change"
```

Migrations live in `backend/migrations/versions/`. Databases created before Alembic was added are not supported. Stop the server, delete the old file, and seed again.

### Maps and places

Map rendering and city search run locally. The map uses public-domain [Natural Earth](https://www.naturalearthdata.com/) geography and shaded relief. City search uses a subset of [GeoNames cities5000](https://download.geonames.org/export/dump/) under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), with simplified names, aliases, and coordinates. Run `uv run scripts/map_data.py` only to regenerate the bundled data from these sources (requires internet access).

## Checks

```sh
npm run check
npm test
npm run build
```

The backend tests use temporary databases.
