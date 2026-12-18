from datetime import UTC, date, datetime
from typing import TYPE_CHECKING, Optional

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.database.session import Base

if TYPE_CHECKING:
    from backend.app.models.payment_allocation import PaymentAllocation
    from backend.app.models.payment_history import PaymentHistory
    from backend.app.models.tenant import Tenant

class Payment(Base):
    __tablename__ = "payments"

    __table_args__ = (
        CheckConstraint("amount > 0", name="ck_payment_amount_positive"),
        CheckConstraint(
            "status IN ('confirmed', 'cancelled')",
            name="ck_payment_status",
        ),
        CheckConstraint(
            "payment_method IN ('bank_transfer', 'cash', 'check', 'direct_debit', 'other')",
            name="ck_payment_method",
        ),
        Index("ix_payments_payment_date", "payment_date"),
        Index("ix_payments_status", "status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)

    payer_tenant_id: Mapped[int | None] = mapped_column(
        ForeignKey("tenants.id"),
        nullable=True,
    )

    payer_name: Mapped[str] = mapped_column(String(150), nullable=False)
    payer_email: Mapped[str | None] = mapped_column(String(255))

    amount: Mapped[int] = mapped_column(BigInteger, nullable=False)

    payment_date: Mapped[date] = mapped_column(Date, nullable=False)

    payment_method: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
    )

    # bank_account_id: Mapped[Optional[int]] = mapped_column(
    #     ForeignKey("bank_accounts.id"),
    #     nullable=True,
    # )

    reference: Mapped[str | None] = mapped_column(String(150))
    notes: Mapped[str | None] = mapped_column(Text)

    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="confirmed",
    )

    receipt_number: Mapped[str] = mapped_column(
        String(30),
        unique=True,
        nullable=False,
    )

    cancellation_reason: Mapped[str | None] = mapped_column(Text)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        nullable=False,
    )

    payer_tenant: Mapped[Optional["Tenant"]] = relationship(
        back_populates="payments",
    )

    allocations: Mapped[list["PaymentAllocation"]] = relationship(
        back_populates="payment",
    )

    history: Mapped[list["PaymentHistory"]] = relationship(
        back_populates="payment",
    )