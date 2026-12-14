from logging.config import fileConfig
import os
from urllib.parse import quote

from sqlalchemy import pool, create_engine

from alembic import context

# this is the Alembic Config object, which provides
# access to the values within the .ini file in use.
config = context.config

# Get database URL from environment and ensure it uses sync driver (psycopg v3 for migrations)
database_url = os.getenv("DATABASE_URL", "")

# Convert asyncpg URL to psycopg (v3) format for sync migrations
if database_url.startswith("postgresql+asyncpg://"):
    # Use psycopg v3 driver (postgresql+psycopg://)
    database_url = database_url.replace(
        "postgresql+asyncpg://", "postgresql+psycopg://")
elif database_url.startswith("postgresql://"):
    # Ensure we use psycopg v3 driver
    database_url = database_url.replace(
        "postgresql://", "postgresql+psycopg://")
elif not database_url and os.getenv("DATABASE_HOST"):
    # Construct from individual env vars using psycopg v3. The same defaults
    # as config.Settings, and no password default: a guessable fallback
    # password is exactly what release phase 3 removed. (The app itself never
    # gets here: modules/schema_manager hands env.py its own connection.)
    db_user = os.getenv("DATABASE_USER", "postgres")
    db_password = os.getenv("DATABASE_PASSWORD", "")
    db_host = os.getenv("DATABASE_HOST", "db")
    db_port = os.getenv("DATABASE_PORT", "5432")
    db_name = os.getenv("DATABASE_NAME", "hoppybrew_db")
    # Encoded like config.Settings.DATABASE_URL, for passwords with "/@:#".
    db_user, db_password = quote(db_user, safe=""), quote(db_password, safe="")
    database_url = f"postgresql+psycopg://{db_user}:{db_password}@{db_host}:{db_port}/{db_name}"

# Fallback to SQLite for testing
if not database_url:
    database_url = "sqlite:///./test.db"

# "%" is ConfigParser interpolation syntax: an encoded password has them.
config.set_main_option("sqlalchemy.url", database_url.replace("%", "%%"))

if "TESTING" not in os.environ and database_url.startswith("sqlite"):
    os.environ["TESTING"] = "1"

# Interpret the config file for Python logging.
# This line sets up loggers basically.
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# add your model's MetaData object here
# for 'autogenerate' support
# from myapp import mymodel
# target_metadata = mymodel.Base.metadata
from database import Base  # type: ignore  # noqa: E402
from Database.Models import *  # noqa: F401,F403,E402

target_metadata = Base.metadata

# other values from the config, defined by the needs of env.py,
# can be acquired:
# my_important_option = config.get_main_option("my_important_option")
# ... etc.


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode.

    This configures the context with just a URL
    and not an Engine, though an Engine is acceptable
    here as well.  By skipping the Engine creation
    we don't even need a DBAPI to be available.

    Calls to context.execute() here emit the given string to the
    script output.

    """
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def _run_with_connection(connection) -> None:
    context.configure(
        connection=connection, target_metadata=target_metadata, compare_type=True
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode.

    When a caller (e.g. the application's startup schema manager) injects a live
    connection via ``config.attributes['connection']`` we reuse it; otherwise we
    create our own engine from the configured URL.
    """
    connection = config.attributes.get("connection", None)
    if connection is not None:
        _run_with_connection(connection)
        return

    url = config.get_main_option("sqlalchemy.url")
    connectable = create_engine(url, poolclass=pool.NullPool)
    with connectable.connect() as connection:
        _run_with_connection(connection)


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
