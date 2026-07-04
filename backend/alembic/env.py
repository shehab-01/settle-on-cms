"""Alembic migration environment for SettleOn.

Design notes:
- Reuses the single declarative Base from database.py (do NOT define another).
- Imports the `models` package so every table registers on Base.metadata,
  which makes future `alembic revision --autogenerate` work.
- The app runtime is async (psycopg v3 async), but migrations run with a
  SYNCHRONOUS psycopg engine — simpler and fully sufficient. psycopg v3 serves
  both sync and async under the same `postgresql+psycopg://` dialect.
- DATABASE_URL is injected into the backend container by docker-compose. Run
  Alembic INSIDE that container so the variable is present, e.g.:
    docker compose -f docker-compose.yml -f docker-compose.local.yml \
        exec backend alembic upgrade head
"""

import os
import sys
from logging.config import fileConfig
from pathlib import Path

from sqlalchemy import create_engine, pool

from alembic import context

# Ensure the backend project root (which holds database.py and models/) is importable.
sys.path.append(str(Path(__file__).resolve().parents[1]))

from database import Base  # noqa: E402  single source-of-truth declarative Base
import models  # noqa: E402,F401  registers all ORM tables on Base.metadata

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def _sync_database_url() -> str:
    raw = os.environ.get("DATABASE_URL", "")
    if not raw:
        raise RuntimeError(
            "DATABASE_URL is not set. Run Alembic inside the backend container so "
            "docker-compose's injected DATABASE_URL is available, e.g.: "
            "`docker compose -f docker-compose.yml -f docker-compose.local.yml "
            "exec backend alembic upgrade head`."
        )
    # Force the synchronous psycopg v3 driver for migrations.
    if raw.startswith("postgresql+asyncpg://"):
        return raw.replace("postgresql+asyncpg://", "postgresql+psycopg://", 1)
    if raw.startswith("postgresql://") and "+psycopg" not in raw:
        return raw.replace("postgresql://", "postgresql+psycopg://", 1)
    return raw


def run_migrations_offline() -> None:
    context.configure(
        url=_sync_database_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    engine = create_engine(_sync_database_url(), poolclass=pool.NullPool)
    with engine.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
        )
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
