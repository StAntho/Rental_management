from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.models.lease_tenant import LeaseTenant
from backend.app.models.payment import Payment
from backend.app.models.payment_allocation import PaymentAllocation
from backend.app.models.rent_schedule import RentSchedule


class PaymentService:
    """Gère les opérations métier liées aux paiements."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def get_unpaid_schedules(self, tenant_id: int) -> list[RentSchedule]:
        """Récupère les échéances non soldées d'un locataire, par ordre FIFO."""

        allocated_amount = (
            select(func.coalesce(func.sum(PaymentAllocation.amount), 0))
            .join(Payment, Payment.id == PaymentAllocation.payment_id)
            .where(
                PaymentAllocation.rent_schedule_id == RentSchedule.id,
                Payment.status == "confirmed",
            )
            .correlate(RentSchedule)
            .scalar_subquery()
        )

        statement = (
            select(RentSchedule)
            .join(
                LeaseTenant,
                LeaseTenant.id == RentSchedule.lease_tenant_id,
            )
            .where(
                LeaseTenant.tenant_id == tenant_id,
                RentSchedule.total_amount > allocated_amount,
            )
            .order_by(
                RentSchedule.due_date.asc(),
                RentSchedule.id.asc(),
            )
        )

        return list(self.db.scalars(statement).all())


    def get_schedule_balance(self, schedule_id: int) -> int:
        """Retourne le solde restant d'une échéance, en centimes."""

        schedule = self.db.get(RentSchedule, schedule_id)

        if schedule is None:
            raise ValueError(f"Échéance {schedule_id} introuvable.")

        statement = (
            select(func.coalesce(func.sum(PaymentAllocation.amount), 0))
            .join(Payment, Payment.id == PaymentAllocation.payment_id)
            .where(
                PaymentAllocation.rent_schedule_id == schedule_id,
                Payment.status == "confirmed",
            )
        )

        allocated_amount = self.db.scalar(statement)

        return max(schedule.total_amount - allocated_amount, 0)


    def suggest_fifo_allocations(
        self,
        tenant_id: int,
        amount: int,
    ) -> dict:
        """Propose une répartition FIFO sans enregistrer les affectations."""

        if amount <= 0:
            raise ValueError("Le montant doit être strictement positif.")

        remaining_amount = amount
        allocations = []

        schedules = self.get_unpaid_schedules(tenant_id)

        for schedule in schedules:
            balance = self.get_schedule_balance(schedule.id)

            if balance <= 0:
                continue

            allocated_amount = min(remaining_amount, balance)

            allocations.append(
                {
                    "rent_schedule_id": schedule.id,
                    "amount": allocated_amount,
                }
            )

            remaining_amount -= allocated_amount

            if remaining_amount == 0:
                break

        return {
            "allocations": allocations,
            "allocated_amount": amount - remaining_amount,
            "unallocated_amount": remaining_amount,
        }