from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    BigInteger,
    DateTime,
    ForeignKey,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.database.session import Base

if TYPE_CHECKING:
    from backend.app.models.payment_allocation import PaymentAllocation


class PaymentAllocationHistory(Base):
    __tablename__ = "payment_allocation_history"

    id: Mapped[int] = mapped_column(primary_key=True)

    payment_allocation_id: Mapped[int] = mapped_column(
        ForeignKey("payment_allocations.id"),
        nullable=False,
        index=True,
    )

    old_amount: Mapped[int] = mapped_column(
        BigInteger,
        nullable=False,
    )

    new_amount: Mapped[int] = mapped_column(
        BigInteger,
        nullable=False,
    )

    reason: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    changed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    payment_allocation: Mapped["PaymentAllocation"] = relationship(
        back_populates="history",
    )