"""Session credits + Stripe Checkout.

Credits gate /session. Checkout uses dynamic price_data (no Stripe dashboard
products to set up); the webhook credits the account after payment. Every
balance change lands in credit_events — that audit trail plus Stripe's own
records is the XPRIZE revenue documentation. Without STRIPE_SECRET_KEY,
checkout reports payments-not-configured and dev keeps working on the free
signup grant.
"""

import time
import uuid

from mockloop import config
from mockloop.auth import _db

OFFERS = [
    {"id": "single", "sessions": 1, "usd_cents": 900, "label": "1 interview"},
    {"id": "pack5", "sessions": 5, "usd_cents": 2900, "label": "5 interviews"},
]


def init_db() -> None:
    with _db() as db:
        db.execute(
            "CREATE TABLE IF NOT EXISTS credit_events ("
            "id TEXT PRIMARY KEY, ts REAL NOT NULL, user_id TEXT NOT NULL, "
            "delta INTEGER NOT NULL, reason TEXT NOT NULL, ref TEXT)"
        )


def _add_event(db, user_id: str, delta: int, reason: str, ref: str | None = None) -> None:
    db.execute(
        "INSERT INTO credit_events (id, ts, user_id, delta, reason, ref) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (uuid.uuid4().hex, time.time(), user_id, delta, reason, ref),
    )


def balance(user_id: str) -> int:
    with _db() as db:
        row = db.execute(
            "SELECT COALESCE(SUM(delta), 0) b FROM credit_events WHERE user_id = ?",
            (user_id,),
        ).fetchone()
    return row["b"]


def grant_signup(user_id: str) -> None:
    """Idempotent free-session grant for new accounts."""
    with _db() as db:
        seen = db.execute(
            "SELECT 1 FROM credit_events WHERE user_id = ? AND reason = 'signup'",
            (user_id,),
        ).fetchone()
        if seen is None and config.FREE_SESSIONS > 0:
            _add_event(db, user_id, config.FREE_SESSIONS, "signup")


def consume(user_id: str, session_id: str) -> bool:
    """Atomically spend one credit; False when the balance is empty."""
    with _db() as db:
        row = db.execute(
            "SELECT COALESCE(SUM(delta), 0) b FROM credit_events WHERE user_id = ?",
            (user_id,),
        ).fetchone()
        if row["b"] < 1:
            return False
        _add_event(db, user_id, -1, "session", session_id)
        return True


def refund(user_id: str, session_id: str) -> None:
    """Give the credit back when a session dies before it really started."""
    with _db() as db:
        _add_event(db, user_id, 1, "refund", session_id)


def payments_enabled() -> bool:
    return bool(config.STRIPE_SECRET_KEY)


def create_checkout(user_id: str, offer_id: str) -> str:
    """Returns a Stripe Checkout URL for the offer."""
    offer = next((o for o in OFFERS if o["id"] == offer_id), None)
    if offer is None:
        raise ValueError(f"unknown offer {offer_id!r}")
    if not payments_enabled():
        raise RuntimeError("payments not configured (STRIPE_SECRET_KEY unset)")
    import stripe

    stripe.api_key = config.STRIPE_SECRET_KEY
    session = stripe.checkout.Session.create(
        mode="payment",
        line_items=[
            {
                "quantity": 1,
                "price_data": {
                    "currency": "usd",
                    "unit_amount": offer["usd_cents"],
                    "product_data": {"name": f"MockLoop — {offer['label']}"},
                },
            }
        ],
        metadata={"user_id": user_id, "sessions": str(offer["sessions"])},
        success_url=f"{config.PUBLIC_WEB_URL}?purchase=success",
        cancel_url=f"{config.PUBLIC_WEB_URL}?purchase=cancelled",
    )
    return session.url


def handle_webhook(payload: bytes, signature: str) -> None:
    """Credits the account on checkout.session.completed; raises on bad sig."""
    import stripe

    event = stripe.Webhook.construct_event(
        payload, signature, config.STRIPE_WEBHOOK_SECRET
    )
    if event["type"] != "checkout.session.completed":
        return
    session = event["data"]["object"]
    meta = session.get("metadata") or {}
    user_id, sessions = meta.get("user_id"), int(meta.get("sessions", 0))
    if not user_id or sessions < 1:
        return
    with _db() as db:
        # Stripe retries webhooks; the checkout session id dedupes.
        seen = db.execute(
            "SELECT 1 FROM credit_events WHERE reason = 'purchase' AND ref = ?",
            (session["id"],),
        ).fetchone()
        if seen is None:
            _add_event(db, user_id, sessions, "purchase", session["id"])
