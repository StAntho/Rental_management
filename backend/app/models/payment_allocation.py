from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.database.session import Base

if TYPE_CHECKING:
    from backend.app.models.payment import Payment
    from backend.app.models.rent_schedule import RentSchedule
    from backend.app.models.payment_allocation_history import PaymentAllocationHistory


class PaymentAllocation(Base):
    __tablename__ = "payment_allocations"

    __table_args__ = (
        CheckConstraint(
            "amount > 0",
            name="ck_payment_allocation_amount_positive",
        ),
        Index("ix_payment_allocations_payment_id", "payment_id"),
        Index("ix_payment_allocations_rent_schedule_id", "rent_schedule_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)

    payment_id: Mapped[int] = mapped_column(
        ForeignKey("payments.id"),
        nullable=False,
    )

    rent_schedule_id: Mapped[int] = mapped_column(
        ForeignKey("rent_schedules.id"),
        nullable=False,
    )

    amount: Mapped[int] = mapped_column(
        BigInteger,
        nullable=False,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    history: Mapped[list["PaymentAllocationHistory"]] = relationship(
        back_populates="payment_allocation",
        cascade="all, delete-orphan",
        order_by="PaymentAllocationHistory.changed_at",
    )

    payment: Mapped["Payment"] = relationship(
        back_populates="allocations",
    )

    rent_schedule: Mapped["RentSchedule"] = relationship(
        back_populates="payment_allocations",
    )