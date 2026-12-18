from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import JSON, DateTime, ForeignKey, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.database.session import Base

if TYPE_CHECKING:
    from backend.app.models.rent_schedule import RentSchedule


class RentScheduleHistory(Base):
    __tablename__ = "rent_schedule_history"

    id: Mapped[int] = mapped_column(primary_key=True)

    rent_schedule_id: Mapped[int] = mapped_column(
        ForeignKey("rent_schedules.id"),
        nullable=False,
        index=True,
    )

    # Origine de la modification : automatic ou manual
    change_type: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
    )

    # Anciennes et nouvelles valeurs
    old_values: Mapped[dict | None] = mapped_column(
        JSON,
        nullable=True,
    )

    new_values: Mapped[dict] = mapped_column(
        JSON,
        nullable=False,
    )

    reason: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    rent_schedule: Mapped["RentSchedule"] = relationship(
        back_populates="history",
    )