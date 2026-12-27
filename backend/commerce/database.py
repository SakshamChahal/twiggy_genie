"""MongoDB connection manager (PyMongo for Atlas; explicit opt-in mongomock only for offline tests)."""

from __future__ import annotations

import logging
from typing import Optional

from pymongo import ASCENDING, DESCENDING, MongoClient
from pymongo.database import Database

from .config import settings

logger = logging.getLogger("twiggy.database")

_client: Optional[object] = None
_db: Optional[Database] = None


def _ensure_indexes(db: Database) -> None:
    db["users"].create_index([("user_id", ASCENDING)], unique=True)
    db["users"].create_index([("email", ASCENDING)], unique=True, sparse=True)

    db["restaurants"].create_index([("id", ASCENDING)], unique=True)
    db["restaurants"].create_index([("city", ASCENDING), ("is_open", ASCENDING)])
    db["restaurants"].create_index([("cuisine", ASCENDING)])
    db["restaurants"].create_index([("rating", DESCENDING)])

    db["dishes"].create_index([("id", ASCENDING)], unique=True)
    db["dishes"].create_index([("restaurant_id", ASCENDING)])
    db["dishes"].create_index([("veg_type", ASCENDING), ("jain_friendly", ASCENDING)])
    db["dishes"].create_index([("price", ASCENDING)])

    db["carts"].create_index([("user_id", ASCENDING)], unique=True)
    db["confirmations"].create_index([("confirmation_id", ASCENDING)], unique=True)
    db["confirmations"].create_index([("user_id", ASCENDING)])
    db["orders"].create_index([("order_id", ASCENDING)], unique=True)
    db["orders"].create_index([("user_id", ASCENDING), ("created_at", DESCENDING)])
    db["conversations"].create_index([("conversation_id", ASCENDING)], unique=True)
    db["conversations"].create_index([("user_id", ASCENDING), ("updated_at", DESCENDING)])


def get_db() -> Database:
    """Return initialized MongoDB database instance."""
    global _client, _db
    if _db is not None:
        return _db

    if settings.USE_IN_MEMORY_DB:
        import mongomock

        logger.warning(
            "USE_IN_MEMORY_DB=true: using ephemeral mongomock database (for offline tests only)."
        )
        _client = mongomock.MongoClient()
        _db = _client[settings.MONGODB_DB_NAME]
        _ensure_indexes(_db)
        return _db

    if not settings.MONGODB_URI:
        raise RuntimeError(
            "MONGODB_URI is not configured. Set MONGODB_URI in backend/.env to your MongoDB Atlas "
            "connection string (or set USE_IN_MEMORY_DB=true ONLY for local offline tests)."
        )

    _client = MongoClient(
        settings.MONGODB_URI,
        serverSelectionTimeoutMS=20000,
        connectTimeoutMS=20000,
        socketTimeoutMS=20000,
        retryWrites=True,
    )
    # Verify connectivity early
    _client.admin.command("ping")
    _db = _client[settings.MONGODB_DB_NAME]
    _ensure_indexes(_db)
    logger.info("Connected to MongoDB database '%s'.", settings.MONGODB_DB_NAME)
    return _db


def set_test_db(db: Database) -> None:
    """Inject a test database (used by pytest fixtures)."""
    global _db
    _ensure_indexes(db)
    _db = db


def close_db() -> None:
    global _client, _db
    if _client is not None and hasattr(_client, "close"):
        _client.close()
    _client = None
    _db = None


def db_backend_name() -> str:
    return "mongomock (offline test mode)" if settings.USE_IN_MEMORY_DB else "mongodb-atlas"
