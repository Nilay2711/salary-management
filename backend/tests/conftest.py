"""Shared test fixtures.

Every test gets a fresh in-memory SQLite database. StaticPool is required:
without it each connection opens its own blank ``:memory:`` database, so
tables created on one connection are invisible to the next.
"""

from collections.abc import Iterator
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.db import Base, get_session
from app.models import Currency


def _new_session() -> Session:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    return Session(engine)


@pytest.fixture
def session() -> Iterator[Session]:
    """A session backed by an empty in-memory database."""
    db_session = _new_session()
    yield db_session
    db_session.close()


@pytest.fixture
def new_session():
    """Factory for additional independent databases.

    Needed by tests that compare two runs, such as seed determinism.
    """
    created: list[Session] = []

    def _factory() -> Session:
        db_session = _new_session()
        created.append(db_session)
        return db_session

    yield _factory
    for db_session in created:
        db_session.close()


@pytest.fixture
def currencies(session: Session) -> dict[str, Currency]:
    """USD, INR and JPY persisted and ready to reference.

    JPY is present in every fixture on purpose: it has no minor unit, so it
    catches code that assumes hundredths.
    """
    rows = [
        Currency(code="USD", name="US Dollar", minor_unit_exponent=2, usd_rate_micros=1_000_000),
        Currency(code="INR", name="Indian Rupee", minor_unit_exponent=2, usd_rate_micros=12_000),
        Currency(code="JPY", name="Japanese Yen", minor_unit_exponent=0, usd_rate_micros=6_700),
    ]
    session.add_all(rows)
    session.commit()
    return {row.code: row for row in rows}


@pytest.fixture
def usd_rate() -> Decimal:
    """Convenience for tests asserting on the base currency rate."""
    return Decimal("1")


@pytest.fixture
def client(session: Session) -> Iterator[TestClient]:
    """The real app, wired to the test session.

    Overriding the get_session dependency is what lets API tests share the
    same in-memory database as the fixtures that set data up.
    """
    from app.main import app

    app.dependency_overrides[get_session] = lambda: session
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
