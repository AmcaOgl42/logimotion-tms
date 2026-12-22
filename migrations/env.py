from alembic import context
from sqlalchemy import engine_from_config, pool

from tms.config import DATENBANK_URL
from tms.db import Base
import tms.core.models  # noqa: F401  (Tabellen registrieren)
import tms.core.stammdaten  # noqa: F401
import tms.modules.buchhaltung.models  # noqa: F401
import tms.modules.frachtbriefe.models  # noqa: F401

config = context.config
if not config.get_main_option("sqlalchemy.url"):
    config.set_main_option("sqlalchemy.url", DATENBANK_URL)
target_metadata = Base.metadata


def run_migrations_offline():
    context.configure(url=config.get_main_option("sqlalchemy.url"), target_metadata=target_metadata,
                      literal_binds=True, render_as_batch=True)
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online():
    connectable = engine_from_config(config.get_section(config.config_ini_section, {}), prefix="sqlalchemy.",
                                     poolclass=pool.NullPool)
    with connectable.connect() as connection:
        # render_as_batch: SQLite kann Spalten nur so ändern
        context.configure(connection=connection, target_metadata=target_metadata, render_as_batch=True)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
