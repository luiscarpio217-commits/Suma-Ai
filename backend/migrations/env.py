"""Online migrations use the same configured database as the app."""
from alembic import context

from app.database import Base, engine
from app import models  # noqa: F401 - register the schema

target = context.config.attributes.get("engine", engine)
with target.connect() as connection:
    if connection.dialect.name == "sqlite":
        connection.exec_driver_sql("BEGIN IMMEDIATE")
    context.configure(connection=connection, target_metadata=Base.metadata,
                      compare_type=True, render_as_batch=True)
    with context.begin_transaction():
        context.run_migrations()
    connection.commit()
