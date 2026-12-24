from alembic import context

from database import Base, make_engine

engine = context.config.attributes.get("engine") or make_engine()

# Batch operations rebuild tables. With foreign keys on, dropping the old table would
# cascade and delete its photos and tags, so check them before committing instead.
with engine.execution_options(write=True, foreign_keys=False).begin() as connection:
    context.configure(connection=connection, target_metadata=Base.metadata, render_as_batch=True)
    context.run_migrations()
    if connection.exec_driver_sql("PRAGMA foreign_key_check").first():
        raise RuntimeError("Migration left rows with broken foreign keys.")
