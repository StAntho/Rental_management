from datetime import date, datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.database.session import Base

if TYPE_CHECKING:
    from backend.app.models.lease_tenant import LeaseTenant
    from backend.app.models.payment_allocation import PaymentAllocation
    from backend.app.models.rent_schedule_history import RentScheduleHistory

class RentSchedule(Base):
    __tablename__ = "rent_schedules"

    __table_args__ = (
        UniqueConstraint(
            "lease_tenant_id",
            "period_year",
            "period_month",
            name="uq_rent_schedule_tenant_period",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)

    lease_tenant_id: Mapped[int] = mapped_column(
        ForeignKey("lease_tenants.id"),
        nullable=False,
        index=True,
    )

    history: Mapped[list["RentScheduleHistory"]] = relationship(
        back_populates="rent_schedule",
        cascade="all, delete-orphan",
        order_by="RentScheduleHistory.created_at",
    )

    # Période concernée
    period_year: Mapped[int] = mapped_column(Integer, nullable=False)
    period_month: Mapped[int] = mapped_column(Integer, nullable=False)

    period_start_date: Mapped[date] = mapped_column(Date, nullable=False)
    period_end_date: Mapped[date] = mapped_column(Date, nullable=False)

    due_date: Mapped[date] = mapped_column(Date, nullable=False)

    # Montants mensuels de référence (en centimes)
    monthly_rent_snapshot: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    monthly_charges_snapshot: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    # Informations du calcul au prorata
    occupied_days: Mapped[int] = mapped_column(Integer, nullable=False)
    days_in_month: Mapped[int] = mapped_column(Integer, nullable=False)

    # Montants facturés (en centimes)
    rent_amount: Mapped[int] = mapped_column(Integer, nullable=False)
    charges_amount: Mapped[int] = mapped_column(Integer, nullable=False)
    total_amount: Mapped[int] = mapped_column(Integer, nullable=False)

    # Historique du calcul initial
    initial_rent_amount: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    initial_charges_amount: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    # Correction manuelle
    is_manually_adjusted: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        nullable=False,
    )

    adjustment_reason: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    # Statut enregistré : pending, partially_paid ou paid
    status: Mapped[str] = mapped_column(
        String(30),
        default="pending",
        nullable=False,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    # Relations
    lease_tenant: Mapped["LeaseTenant"] = relationship(
        back_populates="rent_schedules",
    )

    payment_allocations: Mapped[list["PaymentAllocation"]] = relationship(
        back_populates="rent_schedule",
    )