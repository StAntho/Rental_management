from datetime import date

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.app.database.session import Base
from backend.app.models import ReceiptCounter
from backend.app.services.receipt_service import ReceiptService


@pytest.fixture
def db_session():
    """Crée une base SQLite temporaire pour chaque test."""

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)

    TestingSessionLocal = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
    )

    session = TestingSessionLocal()

    try:
        yield session
    finally:
        session.close()
        engine.dispose()


def test_generate_first_receipt_number(db_session):
    service = ReceiptService(db_session)

    number = service.generate_receipt_number(date(2026, 1, 15))

    assert number == "REC-2026-0001"


def test_generate_sequential_receipt_numbers(db_session):
    service = ReceiptService(db_session)

    first = service.generate_receipt_number(date(2026, 1, 15))
    second = service.generate_receipt_number(date(2026, 1, 16))

    assert first == "REC-2026-0001"
    assert second == "REC-2026-0002"


def test_receipt_counter_is_persisted_after_commit(db_session):
    service = ReceiptService(db_session)

    first = service.generate_receipt_number(date(2026, 1, 15))
    db_session.commit()

    second = service.generate_receipt_number(date(2026, 1, 16))

    assert first == "REC-2026-0001"
    assert second == "REC-2026-0002"


def test_receipt_counters_are_separated_by_year(db_session):
    service = ReceiptService(db_session)

    first_2026 = service.generate_receipt_number(date(2026, 12, 31))
    first_2027 = service.generate_receipt_number(date(2027, 1, 1))
    second_2026 = service.generate_receipt_number(date(2026, 12, 31))

    assert first_2026 == "REC-2026-0001"
    assert first_2027 == "REC-2027-0001"
    assert second_2026 == "REC-2026-0002"


def test_receipt_counter_starts_at_zero(db_session):
    counter = ReceiptCounter(
        year=2026,
        last_number=0,
    )

    db_session.add(counter)
    db_session.commit()

    assert db_session.get(ReceiptCounter, 2026).last_number == 0
    