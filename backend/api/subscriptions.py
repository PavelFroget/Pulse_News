from fastapi import APIRouter, Depends, Header, Request
from fastapi.responses import JSONResponse
from fastapi.concurrency import run_in_threadpool
from sqlalchemy.orm import Session

from backend.app.schemas import PlanResponse, SubscriptionCheckoutResponse, SubscriptionCreate, SubscriptionResponse
from backend.app.security import get_self_user
from backend.db.database import get_db
from backend.db.models import Plan, User
from backend.services import payment, subscription

router = APIRouter(prefix="/subscriptions", tags=["Subscriptions"])


@router.get("/plans", response_model=list[PlanResponse])
def plans(db: Session = Depends(get_db)):
    return db.query(Plan).order_by(Plan.price).all()


@router.post("", response_model=SubscriptionCheckoutResponse, status_code=201, responses={202: {"description": "Тестовый платёж ожидает вебхука"}})
def create(payload: SubscriptionCreate, user: User = Depends(get_self_user), db: Session = Depends(get_db),
           idempotency_key: str = Header(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9._:-]+$")):
    try:
        return subscription.checkout(db, user, payload, idempotency_key)
    except payment.PendingPayment as pending:
        return JSONResponse({"status": "pending", "payment_id": pending.payment_id}, status_code=202)


@router.get("/me", response_model=SubscriptionResponse | None)
def mine(user: User = Depends(get_self_user), db: Session = Depends(get_db), allow_missing: bool = False):
    current = subscription.current(db, user.id)
    if current is None and allow_missing:
        return None
    return subscription.describe(current)


@router.delete("/me", response_model=SubscriptionResponse)
def cancel(user: User = Depends(get_self_user), db: Session = Depends(get_db)):
    return subscription.cancel(db, user.id)


@router.post("/webhook")
async def webhook(request: Request, x_payment_signature: str = Header(default=""), db: Session = Depends(get_db)):
    event = payment.decode_event(await request.body(), x_payment_signature)
    await run_in_threadpool(subscription.webhook, db, event)
    return {"received": True}
