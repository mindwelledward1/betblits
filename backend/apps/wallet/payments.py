"""Gateway deposits: start a DisCHub payment, then credit the wallet exactly
once when DisCHub reports it paid — from the player's status poll, the card
callback, or the background sweep, whichever sees it first. Every one of those
asks DisCHub for the status with our API key; nothing is credited on the word
of an unauthenticated message."""
from __future__ import annotations

import logging
import uuid
from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from . import dischub, services
from .models import PaymentGateway, PaymentMethod, PaymentTransaction

logger = logging.getLogger(__name__)

PROVIDER = 'dischub'
GatewayError = dischub.DischubError

# Unpaid prompts expire on the phone within minutes; give up after a day.
EXPIRE_AFTER = timedelta(hours=24)
# Don't ask DisCHub more often than this per transaction from player polls.
POLL_EVERY = timedelta(seconds=8)


def active_provider() -> str:
    """'dischub' or 'stub': the admin console's choice, else the server's.
    A leftover Paynow setting counts as DisCHub, so it can never fall back to
    the test processor (which credits deposits without taking money)."""
    saved = PaymentGateway.current()
    provider = (saved and saved.provider) or getattr(settings, 'PSP_PROVIDER', 'stub')
    return 'stub' if provider == 'stub' else PROVIDER


def gateway_enabled() -> bool:
    return active_provider() == PROVIDER


def gateway_supports(code: str) -> bool:
    """Whether the live gateway can take this method. The stub test processor
    takes anything; DisCHub takes its own methods only."""
    return code in dischub.METHODS if gateway_enabled() else True


def offered_methods() -> list[PaymentMethod]:
    """Deposit methods to show players: switched on in the admin and
    processable by the live gateway, in the admin's order."""
    return [m for m in PaymentMethod.objects.filter(deposit_enabled=True) if gateway_supports(m.code)]


def deposit_methods() -> list[str]:
    return [m.code for m in offered_methods()]


def check_deposit(method: str, amount: Decimal) -> None:
    """Raise ValueError unless `method` is offered and `amount` is within its
    limits. A blank method is allowed on the stub processor only (older
    clients credit without choosing one)."""
    if not method and not gateway_enabled():
        return
    pm = next((m for m in offered_methods() if m.code == method), None)
    if pm is None:
        raise ValueError('That payment method is not available.')
    if amount < pm.min_deposit:
        raise ValueError(f'The minimum {pm.name} deposit is ${pm.min_deposit:.2f}.')
    if pm.max_deposit is not None and amount > pm.max_deposit:
        raise ValueError(f'The maximum {pm.name} deposit is ${pm.max_deposit:.2f}.')


def check_promo_code(code: str, *, player_id: int, amount: Decimal) -> str:
    """The normalised promo code if this player can use it on this deposit
    ('' when none was entered). Raises ValueError with the reason."""
    if not (code or '').strip():
        return ''
    from apps.promotions import promo_codes
    return promo_codes.find(code, player_id=player_id, amount=amount).code


def _site_name() -> str:
    try:
        from apps.branding.models import SiteIdentity
        return SiteIdentity.load().site_name
    except Exception:  # noqa: BLE001
        return ''


def start_deposit(*, player_id: int, amount: Decimal, method: str, phone: str = '', currency: str = 'USD',
                  promo_code: str = '') -> PaymentTransaction:
    """Create a pending transaction and ask DisCHub to collect it. Raises
    ValueError for bad input (an unusable promo code too) and GatewayError
    if DisCHub refuses or is not set up."""
    promo_code = check_promo_code(promo_code, player_id=player_id, amount=amount)
    if method not in dischub.METHODS:
        raise ValueError('That payment method is not available.')
    if problem := dischub.config_problem():
        raise GatewayError(f'Deposits are not available right now ({problem})')
    phone = dischub.local_phone(phone)   # stored as 07XXXXXXXX; sent to DisCHub as +2637XXXXXXXX
    reference = f'DEP{uuid.uuid4().hex[:16].upper()}'   # 19 characters: DisCHub allows 30
    # Check the whole request before anything is recorded, so bad input is a clear message.
    dischub.build_order(cfg=dischub.get_config(), order_id=reference, amount=amount, currency=currency,
                        method=method, phone=phone)
    txn = PaymentTransaction.objects.create(
        reference=reference, player_id=player_id, provider=PROVIDER,
        method=method, phone=phone, amount=amount, currency=currency.upper(), promo_code=promo_code,
    )
    try:
        started = dischub.initiate(order_id=txn.reference, amount=amount, currency=currency, method=method,
                                   phone=phone, site_name=_site_name())
    except (dischub.DischubError, ValueError) as exc:
        txn.status = PaymentTransaction.Status.FAILED
        txn.note = str(exc)[:255]
        txn.completed_at = timezone.now()
        txn.save(update_fields=['status', 'note', 'completed_at', 'updated_at'])
        raise
    txn.redirect_url = started.redirect_url
    txn.instructions = started.instructions
    txn.qr_code = started.qr_code
    txn.save(update_fields=['redirect_url', 'instructions', 'qr_code', 'updated_at'])
    return txn


@transaction.atomic
def apply_status(reference: str, fields: dict) -> PaymentTransaction | None:
    """Apply DisCHub's (authenticated) status answer to its transaction. Paid
    credits the wallet once (idempotency-keyed on our reference), and only if
    DisCHub's amount and currency match what we asked for."""
    txn = PaymentTransaction.objects.select_for_update().filter(reference=reference).first()
    if txn is None:
        return None
    if txn.status != PaymentTransaction.Status.PENDING:
        return txn  # already final: a repeated answer is a no-op

    provider_status = str(fields.get('status', ''))
    result = dischub.outcome(provider_status)
    txn.provider_status = provider_status[:40]

    if result == 'paid':
        paid = dischub.paid_amount(fields)
        currency = str(fields.get('currency') or txn.currency).upper()
        if paid is None or paid != txn.amount or currency != txn.currency.upper():
            logger.error('dischub amount mismatch on %s: expected %s %s, got %r %r', txn.reference,
                         txn.amount, txn.currency, fields.get('amount'), fields.get('currency'))
            txn.status = PaymentTransaction.Status.FAILED
            txn.note = f'Amount mismatch: DisCHub reported {fields.get("amount")!r} {fields.get("currency")!r}'[:255]
        else:
            services.deposit(
                player_id=txn.player_id, amount=txn.amount,
                idempotency_key=f'wallet:deposit:dischub:{txn.reference}',
                reference=f'psp:dischub:{txn.reference}',
            )
            txn.status = PaymentTransaction.Status.PAID
    elif result == 'failed':
        txn.status = PaymentTransaction.Status.FAILED
        txn.note = str(fields.get('status_reason') or '')[:255]
    if txn.status != PaymentTransaction.Status.PENDING:
        txn.completed_at = timezone.now()
        txn.qr_code = ''
    txn.save()
    return txn


def refresh(txn: PaymentTransaction, *, force: bool = False) -> PaymentTransaction:
    """Ask DisCHub for a pending transaction's status and apply it. Payments
    from a removed gateway (Paynow) are left for staff to settle by hand."""
    if txn.status != PaymentTransaction.Status.PENDING or txn.provider != PROVIDER:
        return txn
    if not force and timezone.now() - txn.updated_at < POLL_EVERY:
        return txn
    try:
        fields = dischub.status(txn.reference)
    except dischub.DischubError as exc:
        logger.warning('dischub status failed for %s: %s', txn.reference, exc)
        PaymentTransaction.objects.filter(pk=txn.pk).update(updated_at=timezone.now())
        return txn
    return apply_status(txn.reference, fields) or txn


def handle_callback(order_id: str) -> PaymentTransaction | None:
    """DisCHub's callback (card payments): its payload is unsigned, so only
    the order id is used, to re-check that order with DisCHub."""
    txn = PaymentTransaction.objects.filter(reference=str(order_id or '')[:40], provider=PROVIDER).first()
    return refresh(txn, force=True) if txn else None


def sweep_pending(*, now=None) -> int:
    """Background pass: re-check pending DisCHub payments (a closed tab must
    not lose a deposit) and expire abandoned ones. Pending payments from a
    removed gateway are never touched: staff settle them from that gateway's
    own records."""
    now = now or timezone.now()
    done = 0
    for txn in PaymentTransaction.objects.filter(status=PaymentTransaction.Status.PENDING, provider=PROVIDER):
        if now - txn.created_at > EXPIRE_AFTER:
            txn = refresh(txn, force=True)
            if txn.status == PaymentTransaction.Status.PENDING:
                PaymentTransaction.objects.filter(pk=txn.pk, status=PaymentTransaction.Status.PENDING).update(
                    status=PaymentTransaction.Status.CANCELLED, note='Expired unpaid', completed_at=now, qr_code='',
                )
            done += 1
        elif refresh(txn, force=True).status != PaymentTransaction.Status.PENDING:
            done += 1
    return done
