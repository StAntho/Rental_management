from datetime import date

from sqlalchemy.orm import Session

from backend.app.models.receipt_counter import ReceiptCounter


class ReceiptService:
    """Gère la numérotation annuelle des reçus."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def generate_receipt_number(self, reference_date: date | None = None) -> str:
        """Génère un numéro de reçu annuel unique."""

        current_date = reference_date or date.today()
        year = current_date.year

        counter = self.db.get(ReceiptCounter, year)

        if counter is None:
            counter = ReceiptCounter(
                year=year,
                last_number=0,
            )
            self.db.add(counter)
            self.db.flush()

        counter.last_number += 1

        return f"REC-{year}-{counter.last_number:04d}"