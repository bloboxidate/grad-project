"""
Alembic environment. Drives online/offline migrations against the URL in the
DATABASE_URL env var (falling back to the sqlalchemy.url in alembic.ini).
"""
from __future__ import annotations

import os
import sys
from logging.config import fileConfig
from pathlib import Path

from alembic import context
from sqlalchemy import engine_from_config, pool

# Make the backend root importable so ``from models import Base`` works.
BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

# Import after sys.path is adjusted.
from db import Base  # noqa: E402
import models  # noqa: E402,F401  (registers all tables on Base)

config = context.config

# Honor DATABASE_URL at runtime so migrations match the app's configured DB URL.
runtime_url = os.getenv("DATABASE_URL")
if runtime_url:
    config.set_main_option("sqlalchemy.url", runtime_url)

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


# Is sqlite.
def _is_sqlite() -> bool:
    return (config.get_main_option("sqlalchemy.url") or "").startswith("sqlite")


# Run migrations offline.
def run_migrations_offline() -> None:
    """Emit SQL to stdout without requiring a live DB connection."""
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        render_as_batch=_is_sqlite(),
    )
    with context.begin_transaction():
        context.run_migrations()


# Run migrations online.
def run_migrations_online() -> None:
    """Apply migrations using a live DB connection."""
    connectable = engine_from_config(
        config.get_section(config.config_ini_section) or {},
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            # SQLite only supports ALTER via "batch" mode (table copy dance).
            render_as_batch=_is_sqlite(),
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()

