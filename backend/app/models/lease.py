from datetime import date, datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    Date,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.database.session import Base

if TYPE_CHECKING:
    from backend.app.models.lease_tenant import LeaseTenant
    from backend.app.models.property import Property

class Lease(Base):
    __tablename__ = "leases"

    id: Mapped[int] = mapped_column(
        primary_key=True,
        index=True,
    )

    property_id: Mapped[int] = mapped_column(
        ForeignKey("properties.id"),
        nullable=False,
        index=True,
    )

    property: Mapped["Property"] = relationship(
        back_populates="leases",
    )

    tenants: Mapped[list["LeaseTenant"]] = relationship(
        back_populates="lease",
        cascade="all, delete-orphan",
    )

    start_date: Mapped[date] = mapped_column(
        Date,
        nullable=False,
    )

    end_date: Mapped[date | None] = mapped_column(
        Date,
        nullable=True,
    )

    actual_end_date: Mapped[date | None] = mapped_column(
        Date,
        nullable=True,
    )

    monthly_rent: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    monthly_charges: Mapped[int] = mapped_column(
        Integer,
        default=0,
        nullable=False,
    )

    security_deposit: Mapped[int] = mapped_column(
        Integer,
        default=0,
        nullable=False,
    )

    payment_day: Mapped[int] = mapped_column(
        Integer,
        default=1,
        nullable=False,
    )

    status: Mapped[str] = mapped_column(
        String(30),
        default="draft",
        nullable=False,
        index=True,
    )

    notes: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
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

    def __repr__(self) -> str:
        return (
            f"<Lease(id={self.id}, property_id={self.property_id}, "
            f"status='{self.status}')>"
        )