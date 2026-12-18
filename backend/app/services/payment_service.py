from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.models.lease_tenant import LeaseTenant
from backend.app.models.payment import Payment
from backend.app.models.payment_allocation import PaymentAllocation
from backend.app.models.payment_history import PaymentHistory
from backend.app.models.rent_schedule import RentSchedule
from backend.app.schemas.payment import PaymentCreate
from backend.app.services.receipt_service import ReceiptService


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

    def create_payment(self, payment_data: PaymentCreate) -> Payment:
        """Enregistre un paiement et ses affectations dans une transaction."""

        try:
            # Vérifier que le total des affectations ne dépasse pas le paiement.
            total_allocated = sum(
                allocation.amount
                for allocation in payment_data.allocations
            )

            if total_allocated > payment_data.amount:
                raise ValueError(
                    "Le total des affectations dépasse le montant du paiement."
                )

            # Regrouper les affectations par échéance pour éviter
            # qu'une même échéance soit contrôlée plusieurs fois séparément.
            allocations_by_schedule = {}

            for allocation in payment_data.allocations:
                schedule_id = allocation.rent_schedule_id

                allocations_by_schedule[schedule_id] = (
                    allocations_by_schedule.get(schedule_id, 0)
                    + allocation.amount
                )

            # Vérifier les soldes disponibles.
            for schedule_id, amount in allocations_by_schedule.items():
                balance = self.get_schedule_balance(schedule_id)
                if amount > balance:
                    raise ValueError(
                        f"L'affectation de {amount} centimes dépasse "
                        f"le solde de l'échéance {schedule_id} "
                        f"({balance} centimes)."
                    )

            # Générer le numéro de reçu à partir de la date du paiement.
            receipt_service = ReceiptService(self.db)
            receipt_number = receipt_service.generate_receipt_number(
                payment_data.payment_date
            )

            # Créer le paiement.
            payment = Payment(
                payer_tenant_id=payment_data.payer_tenant_id,
                payer_name=payment_data.payer_name,
                payer_email=payment_data.payer_email,
                amount=payment_data.amount,
                payment_date=payment_data.payment_date,
                payment_method=payment_data.payment_method,
                reference=payment_data.reference,
                notes=payment_data.notes,
                receipt_number=receipt_number,
                status="confirmed",
            )

            self.db.add(payment)
            self.db.flush()

            history = PaymentHistory(
                payment_id=payment.id,
                action="created",
                old_status=None,
                new_status="confirmed",
                reason=None,
            )

            self.db.add(history)

            # Créer les affectations.
            for schedule_id, amount in allocations_by_schedule.items():
                allocation = PaymentAllocation(
                    payment_id=payment.id,
                    rent_schedule_id=schedule_id,
                    amount=amount,
                )

                self.db.add(allocation)

            self.db.commit()
            self.db.refresh(payment)

            return payment

        except Exception:
            self.db.rollback()
            raise


    def cancel_payment(
        self,
        payment_id: int,
        reason: str,
    ) -> Payment:
        """Annule un paiement confirmé sans supprimer ses affectations."""

        if not reason or not reason.strip():
            raise ValueError("Le motif d'annulation est obligatoire.")

        try:
            payment = self.db.get(Payment, payment_id)

            if payment is None:
                raise ValueError(f"Paiement {payment_id} introuvable.")

            if payment.status == "cancelled":
                raise ValueError("Ce paiement est déjà annulé.")

            payment.status = "cancelled"
            payment.cancellation_reason = reason.strip()
            payment.cancelled_at = datetime.now(UTC)

            history = PaymentHistory(
                payment_id=payment.id,
                action="cancelled",
                old_status="confirmed",
                new_status="cancelled",
                reason=reason.strip(),
            )
            self.db.add(history)

            self.db.commit()
            self.db.refresh(payment)

            return payment

        except Exception:
            self.db.rollback()
            raise