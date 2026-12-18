"""Idempotent additive migration. Run with python -m backend.db.migrations.subscriptions."""
from backend.db.models import Payment, PaymentEvent, Plan, Subscription
from backend.db.session import engine


def upgrade(connection):
    for model in (Plan, Subscription, Payment, PaymentEvent):
        model.__table__.create(connection, checkfirst=True)


if __name__ == "__main__":
    with engine.begin() as connection:
        upgrade(connection)
