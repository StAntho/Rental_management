from datetime import date
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, Date, ForeignKey, Integer
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.database.session import Base

if TYPE_CHECKING:
    from backend.app.models.lease import Lease
    from backend.app.models.rent_schedule import RentSchedule
    from backend.app.models.tenant import Tenant

class LeaseTenant(Base):
    __tablename__ = "lease_tenants"

    id: Mapped[int] = mapped_column(
        primary_key=True,
        index=True,
    )

    lease_id: Mapped[int] = mapped_column(
        ForeignKey("leases.id"),
        nullable=False,
        index=True,
    )

    tenant_id: Mapped[int] = mapped_column(
        ForeignKey("tenants.id"),
        nullable=False,
        index=True,
    )

    lease: Mapped["Lease"] = relationship(
        back_populates="tenants",
    )

    tenant: Mapped["Tenant"] = relationship(
        back_populates="leases",
    )

    rent_share: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    charges_share: Mapped[int] = mapped_column(
        Integer,
        default=0,
        nullable=False,
    )

    start_date: Mapped[date] = mapped_column(
        Date,
        nullable=False,
    )

    end_date: Mapped[date | None] = mapped_column(
        Date,
        nullable=True,
    )

    is_main_tenant: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        nullable=False,
    )

    rent_schedules: Mapped[list["RentSchedule"]] = relationship(
        back_populates="lease_tenant",
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:
        return (
            f"<LeaseTenant(lease_id={self.lease_id}, "
            f"tenant_id={self.tenant_id})>"
        )