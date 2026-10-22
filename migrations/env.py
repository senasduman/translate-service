"""Alembic environment for the asynchronous SQLAlchemy engine."""

from __future__ import annotations

import asyncio
import os
from logging.config import fileConfig

from alembic import context
from dotenv import load_dotenv
from sqlalchemy import pool
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import async_engine_from_config

from translaguard.infrastructure.persistence.base import Base

# Importing the models registers their tables on Base.metadata so autogenerate
# and `alembic check` compare the migrations against the real schema.
from translaguard.infrastructure.persistence.models import (  # noqa: F401
    RefreshSessionRecord,
    TranslationUsageRecord,
    UserRecord,
)

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Migrations need only the database URL. Do not require API keys, signing keys,
# or Turnstile configuration just to run a schema change.
load_dotenv()
database_url = os.environ.get("DATABASE_URL", "").strip()
if not database_url:
    raise RuntimeError("DATABASE_URL is required to run migrations")

# ConfigParser treats percent signs as interpolation markers, so they must be
# escaped before Alembic stores the URL.
config.set_main_option("sqlalchemy.url", database_url.replace("%", "%%"))

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    """Render migration SQL without connecting to the database."""

    context.configure(
        url=config.get_main_option("sqlalchemy.url"),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )

    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        compare_type=True,
    )

    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    connectable = async_engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
        connect_args={"timeout": 10},
    )

    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)

    await connectable.dispose()


def run_migrations_online() -> None:
    asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
