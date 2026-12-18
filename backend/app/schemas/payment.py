from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class PaymentAllocationCreate(BaseModel):
    """Données d'une affectation de paiement."""

    rent_schedule_id: int = Field(gt=0)
    amount: int = Field(gt=0)


class PaymentCreate(BaseModel):
    """Données nécessaires à l'enregistrement d'un paiement."""

    payer_tenant_id: int | None = None
    payer_name: str = Field(min_length=1, max_length=150)
    payer_email: str | None = Field(default=None, max_length=255)

    amount: int = Field(gt=0)
    payment_date: date
    payment_method: Literal[
        "bank_transfer",
        "cash",
        "check",
        "direct_debit",
        "other",
    ]

    reference: str | None = Field(default=None, max_length=150)
    notes: str | None = None

    allocations: list[PaymentAllocationCreate] = Field(default_factory=list)


class PaymentRead(BaseModel):
    """Représentation d'un paiement enregistré."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    payer_tenant_id: int | None
    payer_name: str
    payer_email: str | None
    amount: int
    payment_date: date
    payment_method: str
    reference: str | None
    notes: str | None
    status: str
    receipt_number: str