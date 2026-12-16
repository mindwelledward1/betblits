"""Web push: notifications on players' phones (the BetBlits Android app and
browsers that allow them), even when the site isn't open.

The site's key pair is made on first use and kept in the database. Sending
never raises: a dead subscription (the player uninstalled the app or turned
notifications off) is deleted when the push service says it's gone.
"""
from __future__ import annotations

import base64
import json
import logging
from typing import Optional

from django.utils import timezone

from .models import Notification, PushKeys, PushSubscription

logger = logging.getLogger(__name__)

CONTACT = 'mailto:support@betblits.com'
# Notification kinds that go to the phone (a lost bet stays in the inbox only).
PUSHED_KINDS = {
    Notification.Kind.BET_WON, Notification.Kind.DEPOSIT_CONFIRMED, Notification.Kind.WITHDRAWAL_PROCESSED,
    Notification.Kind.BONUS_CREDITED, Notification.Kind.PROMO_EXPIRING, Notification.Kind.ACCOUNT_ALERT,
}
LINKS = {
    Notification.Kind.BET_WON: '/account/bets',
    Notification.Kind.DEPOSIT_CONFIRMED: '/account/wallet',
    Notification.Kind.WITHDRAWAL_PROCESSED: '/account/wallet',
    Notification.Kind.BONUS_CREDITED: '/promotions',
    Notification.Kind.PROMO_EXPIRING: '/promotions',
}


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b'=').decode()


def keys() -> PushKeys:
    row = PushKeys.objects.order_by('id').first()
    if row is None:
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric import ec
        private = ec.generate_private_key(ec.SECP256R1())
        public = private.public_key().public_bytes(
            serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
        number = private.private_numbers().private_value.to_bytes(32, 'big')
        row = PushKeys.objects.create(public_key=_b64(public), private_key=_b64(number))
    return row


def subscribe(*, player_id: Optional[int], data: dict, user_agent: str = '') -> PushSubscription:
    endpoint = str(data.get('endpoint') or '')
    k = data.get('keys') or {}
    if not endpoint.startswith('https://') or not k.get('p256dh') or not k.get('auth'):
        raise ValueError('That notification subscription isn’t valid.')
    sub, _ = PushSubscription.objects.update_or_create(
        endpoint=endpoint,
        defaults=dict(player_id=player_id, p256dh=str(k['p256dh'])[:200], auth=str(k['auth'])[:100],
                      user_agent=user_agent[:300]),
    )
    return sub


def unsubscribe(endpoint: str) -> int:
    return PushSubscription.objects.filter(endpoint=endpoint).delete()[0]


def send(sub: PushSubscription, payload: dict) -> bool:
    """Deliver one push. Returns True when the push service accepted it."""
    from pywebpush import WebPushException, webpush
    k = keys()
    try:
        webpush(
            subscription_info={'endpoint': sub.endpoint, 'keys': {'p256dh': sub.p256dh, 'auth': sub.auth}},
            data=json.dumps(payload), vapid_private_key=k.private_key,
            vapid_claims={'sub': CONTACT}, ttl=24 * 3600, timeout=10,
        )
    except WebPushException as exc:
        code = getattr(getattr(exc, 'response', None), 'status_code', None)
        if code in (404, 410):
            sub.delete()          # uninstalled, or notifications turned off
        else:
            logger.warning('push to %s failed: %s', sub.id, exc)
        return False
    except Exception:  # noqa: BLE001 — a push must never break what sent it
        logger.exception('push to %s failed', sub.id)
        return False
    PushSubscription.objects.filter(pk=sub.pk).update(last_ok_at=timezone.now())
    return True


def send_to_player(player_id: int, *, title: str, body: str, url: str = '/', tag: str = '') -> int:
    delivered = 0
    for sub in PushSubscription.objects.filter(player_id=player_id):
        delivered += send(sub, {'title': title, 'body': body, 'url': url, 'tag': tag})
    return delivered


def push_notification(notification_id: int) -> int:
    n = Notification.objects.filter(pk=notification_id).first()
    if n is None or n.kind not in PUSHED_KINDS:
        return 0
    return send_to_player(n.player_id, title=n.title, body=n.body, url=LINKS.get(n.kind, '/account/notifications'),
                          tag=f'n{n.id}')


def broadcast(*, title: str, body: str, url: str = '/', sent_by: str = '') -> 'PushBroadcast':
    from .models import PushBroadcast
    subs = list(PushSubscription.objects.all())
    row = PushBroadcast.objects.create(title=title, body=body, url=url, sent_by=sent_by, recipients=len(subs))
    delivered = sum(send(s, {'title': title, 'body': body, 'url': url or '/', 'tag': f'b{row.id}'}) for s in subs)
    PushBroadcast.objects.filter(pk=row.pk).update(delivered=delivered)
    row.delivered = delivered
    return row
