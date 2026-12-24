import os
from contextlib import contextmanager
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import (
    URL, CheckConstraint, Engine, ForeignKey, Index, REAL, Text, create_engine, event, false,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, relationship

HERE = Path(__file__).resolve().parent
DATABASE = os.getenv("DIARY_DB", HERE / "data" / "diary.sqlite3")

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
    __table_args__ = (
        Index("ix_photos_entry_position", "entry_id", "position"),
        {"sqlite_autoincrement": True},
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    entry_id: Mapped[int] = mapped_column(ForeignKey("entries.id", ondelete="CASCADE"))
    position: Mapped[int]
    data: Mapped[bytes] = mapped_column(deferred=True, deferred_raiseload=True)
    ai: Mapped[bool] = mapped_column(server_default=false())
    # The page a web image was found on.
    source: Mapped[str | None] = mapped_column(Text)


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

    @event.listens_for(engine, "begin")
    def begin(connection):
        options = connection.get_execution_options()
        # SQLite ignores this pragma inside a transaction, so set it before BEGIN.
        foreign_keys = "ON" if options.get("foreign_keys", True) else "OFF"
        connection.exec_driver_sql(f"PRAGMA foreign_keys = {foreign_keys}")
        # Include DDL in transactions and reserve the writer before read-modify-write.
        connection.exec_driver_sql("BEGIN IMMEDIATE" if options.get("write") else "BEGIN")

    return engine


@contextmanager
def write_session(engine: Engine):
    with Session(engine.execution_options(write=True)) as session, session.begin():
        yield session


def alembic_config(engine: Engine) -> Config:
    return Config(toml_file=HERE / "pyproject.toml", attributes={"engine": engine})


def init_db(engine: Engine):
    command.upgrade(alembic_config(engine), "head")
