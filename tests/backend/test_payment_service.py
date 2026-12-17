from datetime import date
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from backend.app.database.session import Base
from backend.app.models.lease import Lease
from backend.app.models.lease_tenant import LeaseTenant
from backend.app.models.payment import Payment
from backend.app.models.payment_allocation import PaymentAllocation
from backend.app.models.property import Property
from backend.app.models.rent_schedule import RentSchedule
from backend.app.models.tenant import Tenant
from backend.app.services.payment_service import PaymentService
from sqlalchemy import create_engine, inspect
from sqlalchemy.exc import IntegrityError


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


def test_database_tables_creation(db_session):
    """Vérifie que les tables nécessaires sont réellement créées."""

    inspector = inspect(db_session.bind)
    table_names = set(inspector.get_table_names())

    expected_tables = {
        "properties",
        "tenants",
        "leases",
        "lease_tenants",
        "rent_schedules",
        "payments",
        "payment_allocations",
    }

    assert expected_tables.issubset(table_names)


@pytest.fixture
def tenant_with_schedules(db_session):
    property = Property(
        name="Appartement test",
        address="10 rue de Paris",
        postal_code="75001",
        city="Paris",
        property_type="apartment",
    )

    tenant = Tenant(
        first_name="Jean",
        last_name="Dupont",
    )

    lease = Lease(
        property=property,
        start_date=date(2026, 1, 1),
        monthly_rent=80000,
        monthly_charges=10000,
        security_deposit=80000,
        payment_day=5,
        status="active",
    )

    lease_tenant = LeaseTenant(
        lease=lease,
        tenant=tenant,
        rent_share=100,
        charges_share=100,
        start_date=date(2026, 1, 1),
        is_main_tenant=True,
    )

    schedule_january = RentSchedule(
        lease_tenant=lease_tenant,
        period_year=2026,
        period_month=1,
        period_start_date=date(2026, 1, 1),
        period_end_date=date(2026, 1, 31),
        due_date=date(2026, 1, 5),
        monthly_rent_snapshot=80000,
        monthly_charges_snapshot=10000,
        occupied_days=31,
        days_in_month=31,
        rent_amount=80000,
        charges_amount=10000,
        total_amount=90000,
        initial_rent_amount=80000,
        initial_charges_amount=10000,
        status="pending",
    )

    schedule_february = RentSchedule(
        lease_tenant=lease_tenant,
        period_year=2026,
        period_month=2,
        period_start_date=date(2026, 2, 1),
        period_end_date=date(2026, 2, 28),
        due_date=date(2026, 2, 5),
        monthly_rent_snapshot=80000,
        monthly_charges_snapshot=10000,
        occupied_days=28,
        days_in_month=28,
        rent_amount=80000,
        charges_amount=10000,
        total_amount=90000,
        initial_rent_amount=80000,
        initial_charges_amount=10000,
        status="pending",
    )

    db_session.add(lease_tenant)
    db_session.commit()

    return tenant, schedule_january, schedule_february


def test_suggest_fifo_allocations(
    db_session,
    tenant_with_schedules,
):
    tenant, january, february = tenant_with_schedules

    service = PaymentService(db_session)

    result = service.suggest_fifo_allocations(
        tenant_id=tenant.id,
        amount=120000,
    )

    assert result["allocated_amount"] == 120000
    assert result["unallocated_amount"] == 0

    assert result["allocations"] == [
        {
            "rent_schedule_id": january.id,
            "amount": 90000,
        },
        {
            "rent_schedule_id": february.id,
            "amount": 30000,
        },
    ]


def test_suggest_fifo_allocations_with_remaining_balance(
    db_session,
    tenant_with_schedules,
):
    tenant, january, _february = tenant_with_schedules

    service = PaymentService(db_session)

    result = service.suggest_fifo_allocations(
        tenant_id=tenant.id,
        amount=50000,
    )

    assert result["allocated_amount"] == 50000
    assert result["unallocated_amount"] == 0

    assert result["allocations"] == [
        {
            "rent_schedule_id": january.id,
            "amount": 50000,
        },
    ]


def test_suggest_fifo_allocations_with_overpayment(
    db_session,
    tenant_with_schedules,
):
    tenant, january, february = tenant_with_schedules

    service = PaymentService(db_session)

    result = service.suggest_fifo_allocations(
        tenant_id=tenant.id,
        amount=200000,
    )

    assert result["allocated_amount"] == 180000
    assert result["unallocated_amount"] == 20000

    assert result["allocations"] == [
        {
            "rent_schedule_id": january.id,
            "amount": 90000,
        },
        {
            "rent_schedule_id": february.id,
            "amount": 90000,
        },
    ]


def test_suggest_fifo_allocations_rejects_zero_amount(
    db_session,
    tenant_with_schedules,
):
    tenant, _, _ = tenant_with_schedules
    service = PaymentService(db_session)

    with pytest.raises(ValueError):
        service.suggest_fifo_allocations(tenant.id, 0)


def test_suggest_fifo_allocations_rejects_negative_amount(
    db_session,
    tenant_with_schedules,
):
    tenant, _, _ = tenant_with_schedules
    service = PaymentService(db_session)

    with pytest.raises(ValueError):
        service.suggest_fifo_allocations(tenant.id, -100)


def test_suggest_fifo_allocations_without_schedules(db_session):
    tenant = Tenant(
        first_name="Marie",
        last_name="Martin",
    )
    db_session.add(tenant)
    db_session.commit()

    service = PaymentService(db_session)

    result = service.suggest_fifo_allocations(tenant.id, 50000)

    assert result == {
        "allocations": [],
        "allocated_amount": 0,
        "unallocated_amount": 50000,
    }


def test_get_schedule_balance(db_session, tenant_with_schedules):
    _tenant, january, _ = tenant_with_schedules

    payment = Payment(
        payer_name="Jean Dupont",
        amount=30000,
        payment_date=date(2026, 1, 10),
        payment_method="bank_transfer",
        receipt_number="REC-2026-0001",
        status="confirmed",
    )

    db_session.add(payment)
    db_session.flush()

    allocation = PaymentAllocation(
        payment_id=payment.id,
        rent_schedule_id=january.id,
        amount=30000,
    )

    db_session.add(allocation)
    db_session.commit()

    service = PaymentService(db_session)

    assert service.get_schedule_balance(january.id) == 60000


def test_get_schedule_balance_ignores_cancelled_payment(
    db_session,
    tenant_with_schedules,
):
    _tenant, january, _ = tenant_with_schedules

    payment = Payment(
        payer_name="Jean Dupont",
        amount=30000,
        payment_date=date(2026, 1, 10),
        payment_method="bank_transfer",
        receipt_number="REC-2026-0002",
        status="cancelled",
    )

    db_session.add(payment)
    db_session.flush()

    allocation = PaymentAllocation(
        payment_id=payment.id,
        rent_schedule_id=january.id,
        amount=30000,
    )

    db_session.add(allocation)
    db_session.commit()

    service = PaymentService(db_session)

    assert service.get_schedule_balance(january.id) == 90000


def test_get_schedule_balance_unknown_schedule(db_session):
    service = PaymentService(db_session)

    with pytest.raises(ValueError, match="Échéance 999 introuvable"):
        service.get_schedule_balance(999)


def test_fifo_suggestion_does_not_create_allocations(
    db_session,
    tenant_with_schedules,
):
    tenant, _, _ = tenant_with_schedules

    service = PaymentService(db_session)

    result = service.suggest_fifo_allocations(tenant.id, 50000)

    allocations = db_session.query(PaymentAllocation).all()

    assert result["allocated_amount"] == 50000
    assert allocations == []


def test_fifo_ignores_already_paid_schedule(
    db_session,
    tenant_with_schedules,
):
    tenant, january, february = tenant_with_schedules

    payment = Payment(
        payer_name="Jean Dupont",
        amount=90000,
        payment_date=date(2026, 1, 5),
        payment_method="bank_transfer",
        receipt_number="REC-2026-0003",
        status="confirmed",
    )

    db_session.add(payment)
    db_session.flush()

    allocation = PaymentAllocation(
        payment_id=payment.id,
        rent_schedule_id=january.id,
        amount=90000,
    )

    db_session.add(allocation)
    db_session.commit()

    service = PaymentService(db_session)

    result = service.suggest_fifo_allocations(tenant.id, 50000)

    assert result["allocations"] == [
        {
            "rent_schedule_id": february.id,
            "amount": 50000,
        },
    ]


def test_payment_rejects_zero_amount(db_session):
    payment = Payment(
        payer_name="Jean Dupont",
        amount=0,
        payment_date=date(2026, 1, 5),
        payment_method="bank_transfer",
        receipt_number="REC-2026-0001",
    )

    db_session.add(payment)

    with pytest.raises(IntegrityError):
        db_session.commit()


def test_payment_rejects_negative_amount(db_session):
    payment = Payment(
        payer_name="Jean Dupont",
        amount=-100,
        payment_date=date(2026, 1, 5),
        payment_method="bank_transfer",
        receipt_number="REC-2026-0002",
    )

    db_session.add(payment)

    with pytest.raises(IntegrityError):
        db_session.commit()


def test_payment_allocation_rejects_zero_amount(
    db_session,
    tenant_with_schedules,
):
    tenant, schedule_january, schedule_february = tenant_with_schedules

    payment = Payment(
        payer_name="Jean Dupont",
        amount=90000,
        payment_date=date(2026, 1, 5),
        payment_method="bank_transfer",
        receipt_number="REC-2026-0003",
    )

    db_session.add(payment)
    db_session.flush()

    allocation = PaymentAllocation(
        payment_id=payment.id,
        rent_schedule_id=schedule_january.id,
        amount=0,
    )

    db_session.add(allocation)

    with pytest.raises(IntegrityError):
        db_session.commit()


def test_payment_allocation_rejects_negative_amount(
    db_session,
    tenant_with_schedules,
):
    tenant, schedule_january, schedule_february = tenant_with_schedules

    payment = Payment(
        payer_name="Jean Dupont",
        amount=90000,
        payment_date=date(2026, 1, 5),
        payment_method="bank_transfer",
        receipt_number="REC-2026-0004",
    )

    db_session.add(payment)
    db_session.flush()

    allocation = PaymentAllocation(
        payment_id=payment.id,
        rent_schedule_id=schedule_january.id,
        amount=-100,
    )

    db_session.add(allocation)

    with pytest.raises(IntegrityError):
        db_session.commit()