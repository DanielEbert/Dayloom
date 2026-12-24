# Daybook

![Daybook timeline showing Lake Lucerne and Heidelberg](docs/screenshots/timeline.jpg)

![Lake Lucerne entry showing Chapel Bridge and the Water Tower](docs/screenshots/lake-lucerne.jpg)

A personal diary with a SvelteKit frontend and a local Flask API. Entries and their photos live together in SQLite.

## Run

Use Node.js 22.12+ and [uv](https://docs.astral.sh/uv/). uv manages Python (3.11+) and the backend dependencies.

```sh
npm ci
npm run dev
```

Open [localhost:43871](http://localhost:43871). Vite proxies `/api` to Flask on port 43872. To use the built app, stop the dev command, run `npm run build`, then `npm start` and open [127.0.0.1:43872](http://127.0.0.1:43872).

## Browse and write

- Hover briefly to preview an entry. Scroll or move outside to dismiss it. Click or tap an entry to keep it open. Use the arrow keys or swipe to browse photos, and select the main photo for its full frame.
- Jump between years using the desktop scale, switch to compact view for short notes, or search with **⌘K / Ctrl+K**.
- Follow the trail from each year’s flag. Select a date or marker to open its entry.
- Choose **Day**, **Month**, or **Year** in the editor. Orange markers indicate days, green markers indicate months, and gold markers indicate years. Empty stretches of time are compressed.
- Choose the **…** menu to edit or delete. Drop photos into the editor or use **Add photos**. Select a thumbnail to make it the cover. JPEG, PNG, and WebP uploads are saved as WebP copies up to 2,400 pixels on the long edge. Keep your original files separately.

## Seed an empty diary (optional)

New diaries start empty. The app never seeds on startup. To add three fictional entries and two sample images, run this from the project root:

```sh
uv run --project backend backend/seed_db.py
```

To use your local `backend/seed.py` and `backend/photos/` instead, run:

```sh
uv run --project backend backend/seed_db.py --private
```

Both commands create the database if needed and refuse to add data if any entries already exist. They use the same `DIARY_DB` setting as the app. Refresh the page if the diary is already open.

## Data and privacy

Git ignores `backend/seed.py`, `backend/photos/`, and the default SQLite database. The fictional entries in `backend/dummy_seeds.py` and images in `backend/dummy_photos/` are included in the repository.

This single-user app has no login or database encryption. Keep the servers on loopback.

To back up the diary, stop the server and copy `backend/diary.sqlite3`. Set `DIARY_DB` to an absolute path to use a different file.

The `entries` table stores a heading, body, date (`YYYY`, `YYYY-MM`, or `YYYY-MM-DD`), and optional local time. Each `photos` row holds a WebP image and its position within an entry. Deleting the entry removes all its photos. No external storage, API keys, or network photo requests are needed.

## Checks

```sh
npm run check
npm test
npm run build
```

The backend tests use temporary databases.

## TODO

- on world map mark events

