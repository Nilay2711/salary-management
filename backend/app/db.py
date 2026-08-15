"""Database engine, session factory and declarative base.

The connection string comes from DATABASE_URL so the engine can be swapped
without touching application code. SQLite is the default because it needs no
server, ships with Python, and keeps the test suite in memory.
"""

import os
from collections.abc import Iterator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./salary.db")


class Base(DeclarativeBase):
    """Declarative base for all ORM models."""


engine = create_engine(
    DATABASE_URL,
    # Only meaningful for SQLite: FastAPI serves requests from a thread pool,
    # and SQLite objects are otherwise bound to their creating thread.
    connect_args={"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {},
)

SessionFactory = sessionmaker(bind=engine, expire_on_commit=False)


def get_session() -> Iterator[Session]:
    """FastAPI dependency yielding a session per request."""
    with SessionFactory() as session:
        yield session
