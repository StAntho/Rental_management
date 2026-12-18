from sqlalchemy import Integer
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.database.session import Base


class ReceiptCounter(Base):
    __tablename__ = "receipt_counters"

    year: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
    )

    last_number: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
    )