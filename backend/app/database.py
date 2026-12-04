import os
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.exc import ArgumentError

load_dotenv(Path(__file__).resolve().parents[1] / ".env")


class ProductStorageError(RuntimeError):
    pass


class DatabaseConfigurationError(ProductStorageError):
    pass


@lru_cache(maxsize=4)
def _create_engine(database_url: str) -> Engine:
    return create_engine(database_url, pool_pre_ping=True)


def get_database_engine() -> Engine:
    database_url = os.environ.get("DATABASE_URL")
    if not database_url:
        raise DatabaseConfigurationError("DATABASE_URL is not configured.")
    try:
        return _create_engine(database_url)
    except (ArgumentError, ImportError) as error:
        raise DatabaseConfigurationError(
            "DATABASE_URL is invalid or its database driver is unavailable."
        ) from error
