from datetime import date

import pytest
from sqlalchemy import create_engine, inspect
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from backend.app.database.session import Base
from backend.app.models.lease import Lease
from backend.app.models.lease_tenant import LeaseTenant
from backend.app.models.payment import Payment
from backend.app.models.payment_allocation import PaymentAllocation
from backend.app.models.payment_history import PaymentHistory
from backend.app.models.property import Property
from backend.app.models.receipt_counter import ReceiptCounter
from backend.app.models.rent_schedule import RentSchedule
from backend.app.models.tenant import Tenant
from backend.app.schemas.payment import PaymentCreate
from backend.app.services.payment_service import PaymentService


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
    _, schedule_january, _ = tenant_with_schedules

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
    _, schedule_january, _ = tenant_with_schedules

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

def test_create_payment_without_allocations(db_session):
    """Un paiement peut être enregistré sans affectation."""

    service = PaymentService(db_session)

    payment_data = PaymentCreate(
        payer_name="Jean Dupont",
        amount=50000,
        payment_date=date(2026, 1, 5),
        payment_method="bank_transfer",
    )

    payment = service.create_payment(payment_data)

    assert payment.id is not None
    assert payment.amount == 50000
    assert payment.status == "confirmed"
    assert payment.receipt_number == "REC-2026-0001"
    assert len(payment.allocations) == 0


def test_create_payment_with_multiple_allocations(
    db_session,
    tenant_with_schedules,
):
    """Un paiement peut être réparti sur plusieurs échéances."""

    _, schedule_january, schedule_february = tenant_with_schedules
    service = PaymentService(db_session)

    payment_data = PaymentCreate(
        payer_name="Jean Dupont",
        amount=120000,
        payment_date=date(2026, 1, 5),
        payment_method="bank_transfer",
        allocations=[
            {
                "rent_schedule_id": schedule_january.id,
                "amount": 90000,
            },
            {
                "rent_schedule_id": schedule_february.id,
                "amount": 30000,
            },
        ],
    )

    payment = service.create_payment(payment_data)

    assert len(payment.allocations) == 2
    assert sum(a.amount for a in payment.allocations) == 120000


def test_create_payment_with_unallocated_balance(
    db_session,
    tenant_with_schedules,
):
    """Le reliquat d'un paiement peut rester non affecté."""

    _, schedule_january, _ = tenant_with_schedules
    service = PaymentService(db_session)

    payment_data = PaymentCreate(
        payer_name="Jean Dupont",
        amount=120000,
        payment_date=date(2026, 1, 5),
        payment_method="bank_transfer",
        allocations=[
            {
                "rent_schedule_id": schedule_january.id,
                "amount": 90000,
            },
        ],
    )

    payment = service.create_payment(payment_data)

    allocated = sum(a.amount for a in payment.allocations)

    assert payment.amount == 120000
    assert allocated == 90000
    assert payment.amount - allocated == 30000


def test_create_payment_rejects_allocation_above_schedule_balance(
    db_session,
    tenant_with_schedules,
):
    """Une affectation ne peut pas dépasser le solde d'une échéance."""

    _, schedule_january, _ = tenant_with_schedules
    service = PaymentService(db_session)

    payment_data = PaymentCreate(
        payer_name="Jean Dupont",
        amount=100000,
        payment_date=date(2026, 1, 5),
        payment_method="bank_transfer",
        allocations=[
            {
                "rent_schedule_id": schedule_january.id,
                "amount": 100000,
            },
        ],
    )

    with pytest.raises(ValueError):
        service.create_payment(payment_data)

    assert db_session.query(Payment).count() == 0
    assert db_session.query(PaymentAllocation).count() == 0


def test_create_payment_rejects_allocations_above_payment_amount(
    db_session,
    tenant_with_schedules,
):
    """Les affectations ne peuvent pas dépasser le paiement reçu."""

    _, schedule_january, _ = tenant_with_schedules
    service = PaymentService(db_session)

    payment_data = PaymentCreate(
        payer_name="Jean Dupont",
        amount=50000,
        payment_date=date(2026, 1, 5),
        payment_method="bank_transfer",
        allocations=[
            {
                "rent_schedule_id": schedule_january.id,
                "amount": 60000,
            },
        ],
    )

    with pytest.raises(ValueError):
        service.create_payment(payment_data)

    assert db_session.query(Payment).count() == 0
    assert db_session.query(PaymentAllocation).count() == 0


def test_create_payment_rolls_back_on_commit_failure(
    db_session,
    tenant_with_schedules,
    monkeypatch,
):
    """Une erreur lors du commit annule toute la création."""

    _, schedule_january, _ = tenant_with_schedules
    service = PaymentService(db_session)

    payment_data = PaymentCreate(
        payer_name="Jean Dupont",
        amount=50000,
        payment_date=date(2026, 1, 5),
        payment_method="bank_transfer",
        allocations=[
            {
                "rent_schedule_id": schedule_january.id,
                "amount": 50000,
            },
        ],
    )
    assert db_session.query(PaymentHistory).count() == 0
    

    def failing_commit():
        raise RuntimeError("Erreur simulée pendant le commit")

    monkeypatch.setattr(db_session, "commit", failing_commit)

    with pytest.raises(RuntimeError):
        service.create_payment(payment_data)

    assert db_session.query(Payment).count() == 0
    assert db_session.query(PaymentAllocation).count() == 0
    assert db_session.query(ReceiptCounter).count() == 0


def test_create_payment_rejects_unknown_schedule(db_session):
    """Une affectation vers une échéance inexistante est refusée."""

    service = PaymentService(db_session)

    payment_data = PaymentCreate(
        payer_name="Jean Dupont",
        amount=50000,
        payment_date=date(2026, 1, 5),
        payment_method="bank_transfer",
        allocations=[
            {
                "rent_schedule_id": 99999,
                "amount": 50000,
            },
        ],
    )

    with pytest.raises(ValueError):
        service.create_payment(payment_data)

    assert db_session.query(Payment).count() == 0
    assert db_session.query(PaymentAllocation).count() == 0


def test_create_payment_groups_allocations_for_same_schedule(
    db_session,
    tenant_with_schedules,
):
    """Deux affectations vers la même échéance sont regroupées."""

    _, schedule_january, _ = tenant_with_schedules
    service = PaymentService(db_session)

    payment_data = PaymentCreate(
        payer_name="Jean Dupont",
        amount=70000,
        payment_date=date(2026, 1, 5),
        payment_method="bank_transfer",
        allocations=[
            {
                "rent_schedule_id": schedule_january.id,
                "amount": 40000,
            },
            {
                "rent_schedule_id": schedule_january.id,
                "amount": 30000,
            },
        ],
    )

    payment = service.create_payment(payment_data)

    assert len(payment.allocations) == 1
    assert payment.allocations[0].rent_schedule_id == schedule_january.id
    assert payment.allocations[0].amount == 70000

def test_cancel_payment_successfully(db_session, tenant_with_schedules):
    """Un paiement confirmé peut être annulé."""

    _, schedule_january, _ = tenant_with_schedules
    service = PaymentService(db_session)

    payment = service.create_payment(
        PaymentCreate(
            payer_name="Jean Dupont",
            amount=50000,
            payment_date=date(2026, 1, 5),
            payment_method="bank_transfer",
            allocations=[
                {
                    "rent_schedule_id": schedule_january.id,
                    "amount": 50000,
                },
            ],
        )
    )

    cancelled_payment = service.cancel_payment(
        payment.id,
        "Virement enregistré par erreur.",
    )

    assert cancelled_payment.status == "cancelled"
    assert cancelled_payment.cancellation_reason == (
        "Virement enregistré par erreur."
    )
    assert cancelled_payment.cancelled_at is not None
    assert cancelled_payment.receipt_number == payment.receipt_number


def test_cancel_payment_preserves_allocations(
    db_session,
    tenant_with_schedules,
):
    """L'annulation conserve les affectations pour l'historique."""

    _, schedule_january, _ = tenant_with_schedules
    service = PaymentService(db_session)

    payment = service.create_payment(
        PaymentCreate(
            payer_name="Jean Dupont",
            amount=50000,
            payment_date=date(2026, 1, 5),
            payment_method="bank_transfer",
            allocations=[
                {
                    "rent_schedule_id": schedule_january.id,
                    "amount": 50000,
                },
            ],
        )
    )

    allocation_id = payment.allocations[0].id

    service.cancel_payment(payment.id, "Erreur de saisie.")

    allocation = db_session.get(PaymentAllocation, allocation_id)

    assert allocation is not None
    assert allocation.amount == 50000


def test_cancel_payment_restores_schedule_balance(
    db_session,
    tenant_with_schedules,
):
    """L'annulation libère le montant affecté à l'échéance."""

    _, schedule_january, _ = tenant_with_schedules
    service = PaymentService(db_session)

    payment = service.create_payment(
        PaymentCreate(
            payer_name="Jean Dupont",
            amount=50000,
            payment_date=date(2026, 1, 5),
            payment_method="bank_transfer",
            allocations=[
                {
                    "rent_schedule_id": schedule_january.id,
                    "amount": 50000,
                },
            ],
        )
    )

    assert service.get_schedule_balance(schedule_january.id) == 40000

    service.cancel_payment(payment.id, "Paiement erroné.")

    assert service.get_schedule_balance(schedule_january.id) == 90000


def test_cancel_payment_rejects_empty_reason(
    db_session,
    tenant_with_schedules,
):
    """Un motif vide ou composé d'espaces est refusé."""

    _, schedule_january, _ = tenant_with_schedules
    service = PaymentService(db_session)

    payment = service.create_payment(
        PaymentCreate(
            payer_name="Jean Dupont",
            amount=10000,
            payment_date=date(2026, 1, 5),
            payment_method="bank_transfer",
            allocations=[
                {
                    "rent_schedule_id": schedule_january.id,
                    "amount": 10000,
                },
            ],
        )
    )

    with pytest.raises(ValueError, match="motif d'annulation"):
        service.cancel_payment(payment.id, "   ")

    assert payment.status == "confirmed"


def test_cancel_payment_rejects_unknown_payment(db_session):
    """Un paiement inexistant ne peut pas être annulé."""

    service = PaymentService(db_session)

    with pytest.raises(ValueError, match="introuvable"):
        service.cancel_payment(99999, "Erreur de saisie.")



def test_cancel_payment_rejects_already_cancelled_payment(
    db_session,
    tenant_with_schedules,
):
    """Un paiement ne peut pas être annulé deux fois."""

    service = PaymentService(db_session)

    payment = service.create_payment(
        PaymentCreate(
            payer_name="Jean Dupont",
            amount=10000,
            payment_date=date(2026, 1, 5),
            payment_method="bank_transfer",
        )
    )

    service.cancel_payment(payment.id, "Première annulation.")

    with pytest.raises(ValueError, match="déjà annulé"):
        service.cancel_payment(payment.id, "Deuxième annulation.")

    assert payment.status == "cancelled"
    assert payment.cancellation_reason == "Première annulation."

def test_create_payment_records_history(db_session):
    """La création d'un paiement génère un événement historique."""

    service = PaymentService(db_session)

    payment = service.create_payment(
        PaymentCreate(
            payer_name="Jean Dupont",
            amount=50000,
            payment_date=date(2026, 1, 5),
            payment_method="bank_transfer",
        )
    )

    history = (
        db_session.query(PaymentHistory)
        .filter_by(payment_id=payment.id)
        .one()
    )

    assert history.action == "created"
    assert history.old_status is None
    assert history.new_status == "confirmed"
    assert history.reason is None
    assert history.changed_at is not None


def test_cancel_payment_records_history(db_session):
    """L'annulation génère un événement avec son motif."""

    service = PaymentService(db_session)

    payment = service.create_payment(
        PaymentCreate(
            payer_name="Jean Dupont",
            amount=50000,
            payment_date=date(2026, 1, 5),
            payment_method="bank_transfer",
        )
    )

    service.cancel_payment(
        payment.id,
        "Virement enregistré par erreur.",
    )

    history = (
        db_session.query(PaymentHistory)
        .filter_by(payment_id=payment.id)
        .order_by(PaymentHistory.id)
        .all()
    )

    assert len(history) == 2

    assert history[0].action == "created"
    assert history[0].old_status is None
    assert history[0].new_status == "confirmed"

    assert history[1].action == "cancelled"
    assert history[1].old_status == "confirmed"
    assert history[1].new_status == "cancelled"
    assert history[1].reason == "Virement enregistré par erreur."


def test_failed_cancellation_does_not_create_history(
    db_session,
):
    """Une annulation refusée ne crée aucun événement supplémentaire."""

    service = PaymentService(db_session)

    payment = service.create_payment(
        PaymentCreate(
            payer_name="Jean Dupont",
            amount=50000,
            payment_date=date(2026, 1, 5),
            payment_method="bank_transfer",
        )
    )

    with pytest.raises(ValueError, match="motif d'annulation"):
        service.cancel_payment(payment.id, "   ")

    history = (
        db_session.query(PaymentHistory)
        .filter_by(payment_id=payment.id)
        .all()
    )

    assert len(history) == 1
    assert history[0].action == "created"


def test_double_cancellation_does_not_duplicate_history(
    db_session,
):
    """Une deuxième annulation ne crée pas de nouvel événement."""

    service = PaymentService(db_session)

    payment = service.create_payment(
        PaymentCreate(
            payer_name="Jean Dupont",
            amount=50000,
            payment_date=date(2026, 1, 5),
            payment_method="bank_transfer",
        )
    )

    service.cancel_payment(payment.id, "Première annulation.")

    with pytest.raises(ValueError, match="déjà annulé"):
        service.cancel_payment(payment.id, "Deuxième annulation.")

    history = (
        db_session.query(PaymentHistory)
        .filter_by(payment_id=payment.id)
        .all()
    )

    assert len(history) == 2
    assert history[0].action == "created"
    assert history[1].action == "cancelled"
    assert history[1].reason == "Première annulation."