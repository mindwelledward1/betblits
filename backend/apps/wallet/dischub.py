"""DisCHub (dischub.co.zw) — Zimbabwe payment gateway for player deposits.

Methods we take, using DisCHub's "non-redirect" flows:
- ``ecocash``: DisCHub pushes a PIN prompt to the player's EcoCash phone.
- ``innbucks``: DisCHub returns a payment code and QR code the player pays in the InnBucks app.
- ``card``: DisCHub's ZimSwitch card page, shown embedded (card details never touch our server).

DisCHub documents no signature on its callbacks, so a callback is never trusted
on its own: it only tells us to ask DisCHub for the order's status, with our API
key. The wallet is credited only from that authenticated status answer, and only
if its amount and currency match what we asked for.

API (https://dischub.co.zw/dashboard/api/documentation/):
- POST /api/orders/create/            create an order (JSON, header X-Api-Key)
- POST /api/payment/status/3/step/    an order's status: success | pending | failed
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

import requests
from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import validate_email

BASE_URL = 'https://dischub.co.zw'
CREATE_URL = f'{BASE_URL}/api/orders/create/'
STATUS_URL = f'{BASE_URL}/api/payment/status/3/step/'
CARD_PAGE_URL = f'{BASE_URL}/api/zimswitch/non/redirect/payment/to/{{order_id}}'

# Our method codes -> DisCHub's payment_method values.
PROVIDER_METHOD = {'ecocash': 'ecocash', 'innbucks': 'innbucks', 'card': 'zimswitch'}
METHODS = tuple(PROVIDER_METHOD)
# DisCHub needs the player's mobile number ("sender") for every method.
PHONE_METHODS = METHODS

CURRENCIES = ('USD', 'ZWG')
MAX_ORDER_ID = 30          # DisCHub: unique per merchant, at most 30 characters
MAX_RECIPIENT_NAME = 100   # shown on the EcoCash prompt
MAX_AMOUNT = Decimal('100000')  # DisCHub: more than 0 and less than 100000

TIMEOUT = 25

# DisCHub's answer when the order id is unknown to it (not a failure of the payment).
_NO_ORDER = re.compile(r'no order found', re.I)


class DischubError(Exception):
    """DisCHub refused the request, or could not be reached."""


@dataclass(frozen=True)
class DischubConfig:
    api_key: str
    merchant_email: str
    recipient_name: str
    callback_url: str


def get_config() -> DischubConfig:
    """Credentials saved in the admin console win; the server environment
    (DISCHUB_*) fills anything left blank there."""
    from .models import PaymentGateway
    saved = PaymentGateway.current()
    backend = (getattr(settings, 'DISCHUB_CALLBACK_URL', '')
               or f"{getattr(settings, 'FRONTEND_URL', '').rstrip('/')}/api/wallet/dischub/callback/")
    return DischubConfig(
        api_key=((saved and saved.dischub_api_key) or getattr(settings, 'DISCHUB_API_KEY', '')).strip(),
        merchant_email=((saved and saved.dischub_merchant_email) or getattr(settings, 'DISCHUB_MERCHANT_EMAIL', '')).strip(),
        recipient_name=((saved and saved.dischub_recipient_name) or getattr(settings, 'DISCHUB_RECIPIENT_NAME', '')).strip(),
        callback_url=backend,
    )


def config_problem(cfg: DischubConfig | None = None) -> str:
    """What's missing or wrong in the settings, '' when DisCHub can take payments."""
    cfg = cfg or get_config()
    if not cfg.api_key:
        return 'Add your DisCHub API key (DisCHub dashboard → Gateway → Configurations → Generate).'
    if not cfg.merchant_email:
        return 'Add the email address of your DisCHub merchant account.'
    try:
        validate_email(cfg.merchant_email)
    except ValidationError:
        return 'The DisCHub merchant email is not a valid email address.'
    return ''


def is_configured() -> bool:
    return not config_problem()


def normalise_phone(raw: str) -> str:
    """A Zimbabwe mobile number as DisCHub documents it: +2637XXXXXXXX."""
    digits = ''.join(ch for ch in raw or '' if ch.isdigit())
    for prefix in ('00263', '0263', '263', '0'):   # +263…, 0263… (both documented by DisCHub), 07…
        if digits.startswith(prefix) and len(digits) - len(prefix) == 9:
            digits = digits[len(prefix):]
            break
    if len(digits) != 9 or not digits.startswith('7'):
        raise ValueError('Enter a valid Zimbabwe mobile number, e.g. 0771234567.')
    return f'+263{digits}'


def local_phone(raw: str) -> str:
    """The same number in the site's usual 07XXXXXXXX form (as stored on deposits)."""
    return '0' + normalise_phone(raw)[4:]


def _post(url: str, payload: dict, api_key: str) -> dict:
    try:
        res = requests.post(url, json=payload, timeout=TIMEOUT,
                            headers={'Content-Type': 'application/json', 'X-Api-Key': api_key})
    except requests.RequestException as exc:
        raise DischubError(f'Could not reach DisCHub ({exc.__class__.__name__}). Please try again.') from exc
    try:
        data = res.json()
    except ValueError:
        data = None
    if not isinstance(data, dict):
        raise DischubError(f'DisCHub sent an unexpected answer (HTTP {res.status_code}).')
    if res.status_code in (401, 403):
        raise DischubError(_message(data) or 'DisCHub refused the API key.')
    return data


def _message(data: dict) -> str:
    for k in ('message', 'detail', 'error', 'status_reason'):
        v = data.get(k)
        if isinstance(v, str) and v.strip():
            return v.strip()
    return ''


@dataclass(frozen=True)
class Initiated:
    redirect_url: str     # a page to show the player (card), else ''
    instructions: str     # what the player does next
    qr_code: str          # InnBucks QR code PNG, base64, else ''


_B64 = re.compile(r'^[A-Za-z0-9+/=\s]+$')


def build_order(*, cfg: DischubConfig, order_id: str, amount: Decimal, currency: str, method: str,
                phone: str, site_name: str = '') -> dict:
    """The create-order body, checked against every rule DisCHub documents, so
    a bad request is caught here with a clear message instead of DisCHub's
    "missing or invalid required keys"."""
    if method not in PROVIDER_METHOD:
        raise ValueError('That payment method is not available.')
    if not order_id or len(order_id) > MAX_ORDER_ID:
        raise ValueError('Internal error: payment reference too long.')
    amount = Decimal(amount).quantize(Decimal('0.01'))
    if not (Decimal('0') < amount < MAX_AMOUNT):
        raise ValueError('The amount must be more than $0 and less than $100,000.')
    currency = (currency or '').upper()
    if currency not in CURRENCIES:
        raise ValueError(f'DisCHub takes USD or ZWG only, not {currency or "no currency"}.')
    sender = normalise_phone(phone)
    body = {
        'order_id': order_id,
        'sender': sender,
        'recipient': cfg.merchant_email,
        'amount': float(amount),
        'currency': currency,
        'payment_method': PROVIDER_METHOD[method],
    }
    if method == 'ecocash':
        body['recipient_name'] = (cfg.recipient_name or site_name or 'Deposit')[:MAX_RECIPIENT_NAME]
        body['payment_details'] = {'ecocash_number': sender}
    elif method == 'card' and cfg.callback_url.startswith('https://'):
        # Only the card flow accepts a callback, and only over https.
        body['callback_url'] = cfg.callback_url
    return body


def initiate(*, order_id: str, amount: Decimal, currency: str, method: str, phone: str, site_name: str = '') -> Initiated:
    """Create the order at DisCHub. Raises ValueError for bad input and
    DischubError if DisCHub refuses or can't be reached."""
    cfg = get_config()
    if problem := config_problem(cfg):
        raise DischubError(f'DisCHub is not set up: {problem}')
    body = build_order(cfg=cfg, order_id=order_id, amount=amount, currency=currency, method=method,
                       phone=phone, site_name=site_name)
    reply = _post(CREATE_URL, body, cfg.api_key)
    if str(reply.get('status', '')).lower() != 'success':
        raise DischubError(_message(reply) or 'DisCHub did not accept the payment.')

    if method == 'ecocash':
        return Initiated('', f'Check your phone ({local_phone(phone)}) for the EcoCash prompt and enter your PIN to approve.', '')
    if method == 'innbucks':
        code = str(reply.get('code') or '').strip()
        qr = str(reply.get('qrcode') or '').strip()
        if qr.startswith('data:'):
            qr = qr.split(',', 1)[-1]
        if not _B64.match(qr or ' '):
            qr = ''
        how = 'Open the InnBucks app and scan the QR code'
        how += f', or pay with code {code}.' if code else '.'
        return Initiated('', how, qr)
    return Initiated(CARD_PAGE_URL.format(order_id=order_id),
                     'Enter your card details on the secure DisCHub page below.', '')


def status(order_id: str) -> dict:
    """The order's status from DisCHub, authenticated with our API key.
    Returns DisCHub's fields; ``status`` is 'pending' while DisCHub doesn't
    know the order yet."""
    cfg = get_config()
    if problem := config_problem(cfg):
        raise DischubError(f'DisCHub is not set up: {problem}')
    reply = _post(STATUS_URL, {'order_id': order_id, 'recipient': cfg.merchant_email}, cfg.api_key)
    if _NO_ORDER.search(_message(reply)) and not reply.get('order_id'):
        # DisCHub doesn't know the order (yet): never treat that as a failed payment.
        return {'status': 'pending', 'status_reason': _message(reply)}
    if str(reply.get('status', '')).lower() not in ('success', 'pending', 'failed'):
        raise DischubError(_message(reply) or 'DisCHub sent no status.')
    if str(reply.get('order_id') or order_id) != order_id:
        raise DischubError('DisCHub answered about a different order.')
    return reply


def outcome(dischub_status: str) -> str:
    """Map a DisCHub status onto PaymentTransaction.Status values."""
    s = (dischub_status or '').strip().lower()
    return {'success': 'paid', 'failed': 'failed'}.get(s, 'pending')


def paid_amount(fields: dict) -> Decimal | None:
    try:
        return Decimal(str(fields.get('amount', ''))).quantize(Decimal('0.01'))
    except (InvalidOperation, ValueError):
        return None


def check_credentials() -> str:
    """Prove the saved API key and merchant email work, without creating a
    payment: ask for the status of an order that doesn't exist. DisCHub then
    answers "no order found …" — which means it accepted the key and email.
    Returns a message for the operator; raises DischubError otherwise."""
    import uuid
    cfg = get_config()
    if problem := config_problem(cfg):
        raise DischubError(problem)
    reply = _post(STATUS_URL, {'order_id': f'TEST{uuid.uuid4().hex[:12].upper()}',
                               'recipient': cfg.merchant_email}, cfg.api_key)
    msg = _message(reply)
    if _NO_ORDER.search(msg):
        return ('Connected: DisCHub accepted your API key. Make sure the merchant email is exactly the one on '
                'your DisCHub account; DisCHub only checks it on a real payment.')
    if re.search(r'missing or invalid', msg, re.I):
        raise DischubError('DisCHub says a setting is missing or invalid. Check the merchant email is exactly '
                           'the one on your DisCHub account.')
    if re.search(r'key|auth|permission|unauthori', msg, re.I):
        raise DischubError(f'DisCHub refused the API key: {msg}')
    raise DischubError(f'DisCHub answered: {msg or "nothing we recognise"}')
