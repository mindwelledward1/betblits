import base64
from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import TestCase
from rest_framework.test import APIClient

from apps.accounts import services as account_services

from . import push
from .models import Notification, PushSubscription


def _browser_keys():
    """A real browser-style subscription key pair (P-256) and auth secret."""
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    pub = ec.generate_private_key(ec.SECP256R1()).public_key().public_bytes(
        serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    b64 = lambda b: base64.urlsafe_b64encode(b).rstrip(b'=').decode()  # noqa: E731
    return {'p256dh': b64(pub), 'auth': b64(b'0123456789abcdef')}


class _Resp:
    status_code = 201
    text = ''
    headers: dict = {}
    reason = ''


class PushTests(TestCase):
    def setUp(self):
        self.player = account_services.create_player(username='pat')
        self.user = User.objects.create(username='pat')
        self.player.user = self.user
        self.player.save(update_fields=['user'])

    def test_keys_are_made_once(self):
        a, b = push.keys(), push.keys()
        self.assertEqual(a.pk, b.pk)
        self.assertEqual(len(base64.urlsafe_b64decode(a.public_key + '==')), 65)

    def test_subscribe_and_send_signed(self):
        client = APIClient()
        client.force_authenticate(self.user)
        sub = {'endpoint': 'https://fcm.googleapis.com/fcm/send/abc', 'keys': _browser_keys()}
        self.assertEqual(client.post('/api/notifications/push/subscribe/', {'subscription': sub}, format='json').status_code, 201)
        row = PushSubscription.objects.get()
        self.assertEqual(row.player_id, self.player.id)
        with patch('requests.post', return_value=_Resp()) as post:
            n = Notification.objects.create(player_id=self.player.id, kind='bet_won', title='You won $5', body='Ticket ABC')
            self.assertEqual(push.push_notification(n.id), 1)
        headers = post.call_args.kwargs['headers']
        self.assertIn('vapid', headers['Authorization'].lower())
        self.assertEqual(post.call_args.args[0], sub['endpoint'])

    def test_lost_bets_are_not_pushed_and_gone_phones_are_dropped(self):
        PushSubscription.objects.create(player_id=self.player.id, endpoint='https://push.example/x', **_browser_keys())
        n = Notification.objects.create(player_id=self.player.id, kind='bet_lost', title='Lost')
        self.assertEqual(push.push_notification(n.id), 0)
        gone = _Resp()
        gone.status_code = 410
        with patch('requests.post', return_value=gone):
            push.send_to_player(self.player.id, title='t', body='b')
        self.assertFalse(PushSubscription.objects.exists())

    def test_bad_subscription_and_admin_only_broadcast(self):
        client = APIClient()
        self.assertEqual(client.post('/api/notifications/push/subscribe/', {'subscription': {'endpoint': 'http://x'}}, format='json').status_code, 400)
        self.assertEqual(client.get('/api/notifications/push/key/').status_code, 200)
        client.force_authenticate(self.user)
        self.assertEqual(client.post('/api/admin/notifications/push/', {'title': 'a', 'body': 'b'}, format='json').status_code, 403)
