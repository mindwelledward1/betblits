"""accounts pure utilities — stateless, NO model/Django imports."""
from __future__ import annotations

import re

_USERNAME_RE = re.compile(r'[^a-z0-9_]+')


def normalize_username(raw: str) -> str:
    """Lowercase, trim, collapse illegal chars to underscores."""
    return _USERNAME_RE.sub('_', raw.strip().lower()).strip('_')


def mask_email(email: str) -> str:
    """`john.doe@x.com` -> `j***e@x.com` for safe display/logging."""
    if '@' not in email:
        return email
    local, _, domain = email.partition('@')
    if len(local) <= 2:
        masked = local[:1] + '*'
    else:
        masked = f'{local[0]}***{local[-1]}'
    return f'{masked}@{domain}'


def is_valid_kyc_transition(current: str, nxt: str) -> bool:
    """Pure rule: KYC may only move forward, never back to unverified."""
    order = {'unverified': 0, 'pending': 1, 'verified': 2}
    return order.get(nxt, -1) >= order.get(current, 0)


def normalize_phone(raw: str) -> str:
    """A phone number in one stored form: +2637XXXXXXXX for Zimbabwe mobiles
    (typed as 0771234567, 771234567, 263771234567 or +263 77 123 4567), or
    +<country code><number> for a number typed with + or 00 in front.
    Raises ValueError for anything else."""
    text = (raw or '').strip()
    digits = ''.join(ch for ch in text if ch.isdigit())
    for prefix in ('00263', '0263', '263', '0', ''):
        rest = digits[len(prefix):] if digits.startswith(prefix) else None
        if rest is not None and len(rest) == 9 and rest.startswith('7'):
            return f'+263{rest}'
    international = text.startswith('+') or digits.startswith('00')
    if international:
        digits = digits[2:] if digits.startswith('00') else digits
        if 8 <= len(digits) <= 15 and not digits.startswith('0'):
            return f'+{digits}'
    raise ValueError('Enter a valid phone number, e.g. 0771234567.')


def looks_like_phone(raw: str) -> bool:
    text = (raw or '').strip().replace(' ', '').replace('-', '')
    return bool(text) and (text[0] == '+' or text.isdigit())


def username_from_name(full_name: str) -> str:
    """A public nickname made from the first name: 'tendai4821'. Shown in chat and
    on leaderboards instead of the phone number, which stays private."""
    import secrets
    first = normalize_username((full_name or '').split()[0] if (full_name or '').split() else '')[:16] or 'player'
    return f'{first}{secrets.randbelow(9000) + 1000}'
