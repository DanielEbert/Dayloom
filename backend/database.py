import os
from contextlib import contextmanager
from pathlib import Path

from sqlalchemy import (
    URL, CheckConstraint, Engine, ForeignKey, Index, REAL, Text, create_engine, event, inspect,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, relationship

HERE = Path(__file__).resolve().parent
DATABASE = os.getenv("DIARY_DB", HERE / "diary.sqlite3")

# SQLite accepts a CHECK that evaluates to NULL, so test presence explicitly.
VALID_LOCATION = """
    (location IS NULL AND country IS NULL AND lat IS NULL AND lng IS NULL)
    OR (location IS NOT NULL AND country IS NOT NULL AND lat IS NOT NULL AND lng IS NOT NULL
        AND lat BETWEEN -90 AND 90 AND lng BETWEEN -180 AND 180)
"""


class Base(DeclarativeBase):
    pass


class Entry(Base):
    __tablename__ = "entries"
    __table_args__ = (
        CheckConstraint(VALID_LOCATION, name="valid_location"),
        {"sqlite_autoincrement": True},
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    date: Mapped[str] = mapped_column(Text)
    time: Mapped[str] = mapped_column(Text)
    heading: Mapped[str] = mapped_column(Text)
    body: Mapped[str] = mapped_column(Text)
    location: Mapped[str | None] = mapped_column(Text)
    country: Mapped[str | None] = mapped_column(Text)
    lat: Mapped[float | None] = mapped_column(REAL)
    lng: Mapped[float | None] = mapped_column(REAL)
    photos: Mapped[list["Photo"]] = relationship(
        order_by="Photo.position", cascade="all, delete-orphan", passive_deletes=True,
    )
    tags: Mapped[list["EntryTag"]] = relationship(
        order_by="EntryTag.position", cascade="all, delete-orphan", passive_deletes=True,
    )


class Photo(Base):
    __tablename__ = "photos"
    __table_args__ = {"sqlite_autoincrement": True}

    id: Mapped[int] = mapped_column(primary_key=True)
    entry_id: Mapped[int] = mapped_column(ForeignKey("entries.id", ondelete="CASCADE"))
    position: Mapped[int]
    data: Mapped[bytes] = mapped_column(deferred=True, deferred_raiseload=True)


photo_order = Index("ix_photos_entry_position", Photo.entry_id, Photo.position)


class EntryTag(Base):
    __tablename__ = "entry_tags"

    entry_id: Mapped[int] = mapped_column(ForeignKey("entries.id", ondelete="CASCADE"), primary_key=True)
    position: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(Text)


def make_engine(database=DATABASE) -> Engine:
    engine = create_engine(URL.create("sqlite", database=str(database)))

    @event.listens_for(engine, "connect")
    def configure(connection, _):
        connection.isolation_level = None
        connection.execute("PRAGMA foreign_keys = ON")

    @event.listens_for(engine, "begin")
    def begin(connection):
        # Include DDL in transactions and reserve the writer before read-modify-write.
        write = connection.get_execution_options().get("write")
        connection.exec_driver_sql("BEGIN IMMEDIATE" if write else "BEGIN")

    return engine


@contextmanager
def write_session(engine: Engine):
    with Session(engine.execution_options(write=True)) as session, session.begin():
        yield session


def init_db(engine: Engine):
    with engine.execution_options(write=True).begin() as connection:
        sql = connection.exec_driver_sql
        version = sql("PRAGMA user_version").scalar_one()
        if version > 4:
            raise RuntimeError(f"Unsupported diary schema version {version}")
        if version == 4:
            return

        Base.metadata.create_all(connection)
        # ALTER in place preserves IDs, sqlite_sequence and the child foreign keys.
        schema = inspect(connection)
        if "location" not in {column["name"] for column in schema.get_columns("entries")}:
            sql("ALTER TABLE entries ADD COLUMN location TEXT")
            sql("ALTER TABLE entries ADD COLUMN country TEXT")
            sql("ALTER TABLE entries ADD COLUMN lat REAL")
            sql(f"ALTER TABLE entries ADD COLUMN lng REAL CONSTRAINT valid_location CHECK ({VALID_LOCATION})")
        if schema.has_table("entry_locations"):
            if sql("PRAGMA foreign_key_check(entry_locations)").first():
                raise RuntimeError("Cannot migrate locations with missing entries.")
            sql("""
                UPDATE entries SET (location, country, lat, lng) = (
                    SELECT name, country, lat, lng FROM entry_locations WHERE entry_id = entries.id
                )
            """)
            sql("DROP TABLE entry_locations")
        photo_order.create(connection, checkfirst=True)
        sql("PRAGMA user_version = 4")
