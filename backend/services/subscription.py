import calendar
import hashlib
import logging
from datetime import datetime, timezone
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import update
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from backend.app.config import settings
from backend.db.database import SessionLocal

from backend.db.models import Payment, PaymentEvent, Plan, Subscription
from backend.services import payment as gateway


def period_end(start, period):
    months = {"month": 1, "year": 12}[period]
    year, month = divmod(start.year * 12 + start.month - 1 + months, 12)
    return start.replace(year=year, month=month + 1, day=min(start.day, calendar.monthrange(year, month + 1)[1]))


def current(db, user_id):
    return (db.query(Subscription).filter_by(user_id=user_id).filter(Subscription.started_at.is_not(None))
            .order_by(Subscription.created_at.desc()).first())


def has_access(sub):
    return bool(sub and sub.expires_at and sub.expires_at > datetime.utcnow())


def describe(sub):
    if not sub or not sub.started_at:
        raise HTTPException(404, "Subscription not found")
    status = ("active" if sub.auto_renew else "canceled") if has_access(sub) else "expired"
    return dict(subscription_id=sub.id, plan=sub.plan, status=status, auto_renew=sub.auto_renew,
                started_at=sub.started_at.replace(tzinfo=timezone.utc),
                expires_at=sub.expires_at.replace(tzinfo=timezone.utc))


def settle(db, payment, state):
    # A single conditional UPDATE claims each transition, including concurrent webhooks.
    allowed = {"succeeded": ["pending"], "failed": ["pending"], "refunded": ["pending", "succeeded"]}
    stmt = update(Payment).where(Payment.id == payment.id, Payment.status.in_(allowed[state]))
    if not db.execute(stmt.values(status=state)).rowcount:
        return
    sub = db.query(Subscription).filter_by(id=payment.subscription_id).with_for_update().populate_existing().one()
    now = datetime.utcnow()
    if state == "succeeded":
        sub.started_at = sub.started_at or now
        sub.expires_at = period_end(max(now, sub.expires_at or now), payment.period)
        payment.paid_until = sub.expires_at
    elif state == "refunded" and sub.expires_at and payment.paid_until and payment.paid_until < sub.expires_at:
        return  # A refund of an older period does not revoke a later paid period.
    else:
        if state == "refunded":
            sub.expires_at = now
        sub.auto_renew = False
        sub.owner_slot = None
        sub.payment_method_token = None


def process(db, payment):
    sub = db.get(Subscription, payment.subscription_id)
    if payment.status == "pending":
        state = gateway.charge(sub.payment_method_token)
        if state != "pending":
            settle(db, payment, state)
        db.commit()
        db.refresh(payment)
    if payment.status == "pending":
        raise gateway.PendingPayment(payment.id)
    if payment.status != "succeeded":
        raise HTTPException(402, "Payment was declined or refunded")
    db.refresh(sub)
    return {**describe(sub), "payment_id": payment.id}


def new_payment(sub, plan, key, fingerprint):
    return Payment(id=str(uuid4()), subscription_id=sub.id, user_id=sub.user_id, request_key=key,
                   fingerprint=fingerprint, amount=plan.price, currency=plan.currency, period=plan.period)


def checkout(db, user, payload, key):
    gateway.check_enabled()
    plan = db.get(Plan, payload.plan_id)
    if not plan:
        raise HTTPException(422, "Unknown plan")
    digest = hashlib.sha256((plan.id + ":" + payload.payment_method_token).encode()).hexdigest()
    request_key = "checkout:" + key
    for _ in range(2):
        payment = db.query(Payment).filter_by(user_id=user.id, request_key=request_key).first()
        if payment:
            if payment.fingerprint != digest:
                raise HTTPException(409, "Idempotency key was used for another request")
            return process(db, payment)
        reserved = db.query(Subscription).filter_by(owner_slot=user.id).first()
        if reserved:
            if has_access(reserved) or reserved.auto_renew:
                if db.query(Payment.id).filter_by(user_id=user.id, request_key=request_key).first():
                    continue
                raise HTTPException(409, "There is an active subscription or payment in progress")
            reserved.owner_slot = None
            db.flush()
        sub = Subscription(id=str(uuid4()), user_id=user.id, owner_slot=user.id, plan_id=plan.id,
                           payment_method_token=payload.payment_method_token)
        db.add(sub)
        try:
            db.flush()
            payment = new_payment(sub, plan, request_key, digest)
            db.add(payment)
            db.flush()  # Unique owner and request key serialize competing checkouts.
        except IntegrityError:
            db.rollback()
            continue
        return process(db, payment)
    raise HTTPException(409, "Concurrent checkout; retry with the same key")


def cancel(db, user_id):
    sub = current(db, user_id)
    describe(sub)
    sub.auto_renew = False
    db.commit()
    return describe(sub)


def webhook(db, event):
    payment = db.get(Payment, event.payment_id)
    if not payment:
        raise HTTPException(404, "Unknown payment")
    if payment.amount != event.amount or payment.currency != event.currency:
        raise HTTPException(409, "Payment details do not match")
    try:
        db.add(PaymentEvent(event_id=event.event_id, payment_id=payment.id))
        db.flush()
    except IntegrityError:
        db.rollback()
        prior = db.get(PaymentEvent, event.event_id)
        if prior and prior.payment_id == payment.id:
            return
        if prior:
            raise HTTPException(409, "Event ID belongs to another payment")
        raise
    settle(db, payment, event.status)
    db.commit()


def renew(db, sub_id):
    sub = db.query(Subscription).filter_by(id=sub_id).with_for_update().populate_existing().one()
    now = datetime.utcnow()
    if not sub.auto_renew or not sub.expires_at or sub.expires_at > now:
        return
    key = "renew:" + sub.id + ":" + sub.expires_at.isoformat()
    payment = db.query(Payment).filter_by(user_id=sub.user_id, request_key=key).first()
    if not payment:
        payment = new_payment(sub, sub.plan, key, "")
        db.add(payment)
        try:
            db.flush()
        except IntegrityError:
            db.rollback()
            return
    return process(db, payment)


def renew_due():
    if settings.PAYMENT_MODE == "disabled":
        return
    with SessionLocal() as db:
        due = db.query(Subscription.id).filter(
            Subscription.auto_renew.is_(True), Subscription.expires_at <= datetime.utcnow()
        ).all()
    for (sub_id,) in due:
        with SessionLocal() as db:
            try:
                renew(db, sub_id)
            except (SQLAlchemyError, HTTPException, gateway.PendingPayment):
                logging.getLogger("pulsenews.billing").warning("Scheduled payment could not complete")
