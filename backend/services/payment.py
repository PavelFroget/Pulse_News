"""Local RUB payment simulator. No network client or provider credentials."""
import hashlib
import hmac
import json

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from typing import Literal

from backend.app.config import settings


class PendingPayment(Exception):
    def __init__(self, payment_id):
        self.payment_id = payment_id


class PaymentNotification(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    event_id: str = Field(min_length=1, max_length=128)
    payment_id: str = Field(min_length=1, max_length=36)
    currency: Literal["RUB"]
    amount: int = Field(gt=0)
    status: Literal["succeeded", "failed", "refunded"]


def check_enabled():
    if settings.PAYMENT_MODE != "test":
        raise HTTPException(503, "Тестовые платежи отключены")


def charge(token):
    check_enabled()
    if token == "pm_timeout":
        raise HTTPException(504, "Имитатор не подтвердил платёж вовремя")
    return {"pm_demo": "succeeded", "pm_declined": "failed", "pm_pending": "pending"}[token]


def decode_event(body, signature):
    check_enabled()
    if not settings.PAYMENT_WEBHOOK_SECRET:
        raise HTTPException(503, "Не настроена подпись тестовых уведомлений")
    expected = hmac.new(settings.PAYMENT_WEBHOOK_SECRET.encode(), body, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(signature.encode(), expected.encode()):
        raise HTTPException(401, "Неверная подпись")
    try:
        event = PaymentNotification.model_validate(json.loads(body))
    except (ValueError, ValidationError):
        raise HTTPException(422, "Неверный формат уведомления") from None
    return event
