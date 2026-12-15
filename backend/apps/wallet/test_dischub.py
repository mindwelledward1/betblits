"""DisCHub deposits: the requests we send match DisCHub's documented format,
and the wallet is credited exactly once — only from DisCHub's authenticated
status answer with the right amount, never from an unsigned callback body."""
from __future__ import annotations

from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from apps.accounts import services as account_services
from apps.wallet import dischub, payments
from apps.wallet import services as wallet_services
from apps.wallet.models import LedgerEntry, PaymentTransaction

D = Decimal
KEY = 'a1b2c3d4e5f60718293a4b5c6d7e8f90'
EMAIL = 'merchant@example.com'
DISCHUB = override_settings(
    PSP_PROVIDER='dischub', DISCHUB_API_KEY=KEY, DISCHUB_MERCHANT_EMAIL=EMAIL,
    DISCHUB_RECIPIENT_NAME='BetBlits', DISCHUB_CALLBACK_URL='', FRONTEND_URL='https://betblits.test',
)


class _FakeResponse:
    def __init__(self, data, status_code=200):
        self._data = data
        self.status_code = status_code

    def json(self):
        if isinstance(self._data, Exception):
            raise self._data
        return self._data


CREATED = {'status': 'success', 'message': 'order created successfully', 'response_code': 201,
           'ecocash_status': 'PENDING SUBSCRIBER VALIDATION'}


def _player(username):
    player = account_services.create_player(username=username)
    user = User.objects.create(username=username)
    user.set_unusable_password()
    user.save()
    player.user = user
    player.save(update_fields=['user'])
    return player, user


def _status(txn, status='success', amount=None, currency='USD'):
    return {'order_id': txn.reference, 'recipient': 'BetBlits', 'sender': '+263771234567', 'status': status,
            'status_reason': '', 'currency': currency, 'amount': amount or f'{txn.amount:.2f}',
            'timestamp': '2026-12-15 10:00:00.000000+00:00'}


class PhoneTests(TestCase):
    def test_phone_normalisation(self):
        for raw in ('0771234567', '+263 77 123 4567', '263771234567', '0263771234567', '771234567'):
            self.assertEqual(dischub.normalise_phone(raw), '+263771234567')
        self.assertEqual(dischub.local_phone('+263771234567'), '0771234567')
        for bad in ('12345', '0242123456', ''):
            with self.assertRaises(ValueError):
                dischub.normalise_phone(bad)


@DISCHUB
class OrderFormatTests(TestCase):
    """Every rule DisCHub documents is checked before a request is sent."""

    def order(self, **kw):
        args = dict(cfg=dischub.get_config(), order_id='DEP0123456789ABCDEF', amount=D('14.58'), currency='USD',
                    method='ecocash', phone='0771234567')
        return dischub.build_order(**{**args, **kw})

    def test_ecocash_matches_the_documented_example(self):
        self.assertEqual(self.order(), {
            'order_id': 'DEP0123456789ABCDEF', 'sender': '+263771234567', 'recipient': EMAIL,
            'amount': 14.58, 'currency': 'USD', 'payment_method': 'ecocash',
            'recipient_name': 'BetBlits', 'payment_details': {'ecocash_number': '+263771234567'},
        })

    def test_innbucks_and_card(self):
        inn = self.order(method='innbucks')
        self.assertEqual(inn['payment_method'], 'innbucks')
        self.assertNotIn('payment_details', inn)
        card = self.order(method='card')
        self.assertEqual(card['payment_method'], 'zimswitch')
        self.assertEqual(card['callback_url'], 'https://betblits.test/api/wallet/dischub/callback/')
        with override_settings(FRONTEND_URL='http://localhost'):
            self.assertNotIn('callback_url', self.order(method='card'))  # DisCHub takes https only

    def test_rules(self):
        for bad in (dict(currency='EUR'), dict(amount=D('0')), dict(amount=D('100000')), dict(order_id='X' * 31),
                    dict(phone='123'), dict(method='onemoney')):
            with self.assertRaises(ValueError, msg=bad):
                self.order(**bad)
        self.assertEqual(self.order(currency='zwg')['currency'], 'ZWG')
        long_name = self.order(cfg=dischub.DischubConfig(KEY, EMAIL, 'N' * 150, ''))
        self.assertEqual(len(long_name['recipient_name']), 100)


@DISCHUB
class DischubDepositTests(TestCase):
    def setUp(self):
        self.player, self.user = _player('dischub_punter')
        self.api = APIClient()
        self.api.force_authenticate(self.user)

    def _start(self, method='ecocash', amount='25', phone='0771234567', reply=None):
        with patch('apps.wallet.dischub.requests.post', return_value=_FakeResponse(reply or CREATED)) as post:
            res = self.api.post('/api/wallet/deposit/', {'amount': amount, 'method': method, 'phone': phone}, format='json')
        return res, post

    def _poll(self, txn, reply):
        PaymentTransaction.objects.filter(pk=txn.pk).update(updated_at=txn.created_at.replace(year=2000))
        with patch('apps.wallet.dischub.requests.post', return_value=_FakeResponse(reply)) as post:
            res = self.api.get(f'/api/wallet/deposits/{txn.reference}/')
        return res, post

    def test_start_sends_the_documented_request_and_does_not_credit(self):
        res, post = self._start()
        self.assertEqual(res.status_code, 202, res.content)
        body = res.json()
        self.assertEqual((body['status'], body['method']), ('pending', 'ecocash'))
        self.assertIn('0771234567', body['instructions'])
        self.assertEqual(post.call_args.args[0], 'https://dischub.co.zw/api/orders/create/')
        self.assertEqual(post.call_args.kwargs['headers'], {'Content-Type': 'application/json', 'X-Api-Key': KEY})
        sent = post.call_args.kwargs['json']
        txn = PaymentTransaction.objects.get()
        self.assertEqual(sent['order_id'], txn.reference)
        self.assertLessEqual(len(sent['order_id']), 30)
        self.assertEqual((sent['amount'], sent['currency'], sent['recipient']), (25.0, 'USD', EMAIL))
        self.assertEqual((txn.provider, txn.phone), ('dischub', '0771234567'))
        self.assertEqual(wallet_services.get_balance(self.player.id), D('0'))

    def test_status_poll_credits_once(self):
        self._start()
        txn = PaymentTransaction.objects.get()
        res, post = self._poll(txn, _status(txn))
        self.assertEqual(post.call_args.args[0], 'https://dischub.co.zw/api/payment/status/3/step/')
        self.assertEqual(post.call_args.kwargs['json'], {'order_id': txn.reference, 'recipient': EMAIL})
        self.assertEqual((res.json()['status'], res.json()['balance']), ('paid', '25.00'))
        self._poll(txn, _status(txn))  # asked again: no second credit
        self.assertEqual(LedgerEntry.objects.filter(kind='deposit').count(), 1)
        self.assertEqual(wallet_services.get_balance(self.player.id), D('25.00'))

    def test_pending_and_unknown_order_stay_pending(self):
        self._start()
        txn = PaymentTransaction.objects.get()
        self.assertEqual(self._poll(txn, _status(txn, 'pending'))[0].json()['status'], 'pending')
        not_yet = {'status': 'failed', 'message': 'no order found matching the provided order_id and recipient'}
        self.assertEqual(self._poll(txn, {'message': not_yet['message']})[0].json()['status'], 'pending')
        self.assertEqual(self._poll(txn, not_yet)[0].json()['status'], 'pending')
        self.assertEqual(self._poll(txn, {**_status(txn), 'order_id': 'SOMEONEELSE'})[0].json()['status'], 'pending')

    def test_amount_or_currency_mismatch_never_credits(self):
        for kw in (dict(amount='2.50'), dict(currency='ZWG')):
            PaymentTransaction.objects.all().delete()
            self._start()
            txn = PaymentTransaction.objects.get()
            self._poll(txn, _status(txn, **kw))
            txn.refresh_from_db()
            self.assertEqual(txn.status, 'failed', kw)
        self.assertEqual(wallet_services.get_balance(self.player.id), D('0'))

    def test_failed_payment_is_final(self):
        self._start()
        txn = PaymentTransaction.objects.get()
        self._poll(txn, _status(txn, 'failed'))
        self._poll(txn, _status(txn))  # a late "success" can't revive it
        txn.refresh_from_db()
        self.assertEqual(txn.status, 'failed')
        self.assertEqual(wallet_services.get_balance(self.player.id), D('0'))

    def test_callback_body_is_never_trusted(self):
        self._start(method='card')
        txn = PaymentTransaction.objects.get()
        # A forged "success" callback: we ask DisCHub, which says pending.
        with patch('apps.wallet.dischub.requests.post', return_value=_FakeResponse(_status(txn, 'pending'))) as post:
            res = APIClient().post('/api/wallet/dischub/callback/', {'order_id': txn.reference, 'status': 'success',
                                                                    'amount': '25.00'}, format='json')
        self.assertEqual(res.status_code, 200)
        self.assertEqual(post.call_args.args[0], dischub.STATUS_URL)
        txn.refresh_from_db()
        self.assertEqual(txn.status, 'pending')
        with patch('apps.wallet.dischub.requests.post', return_value=_FakeResponse(_status(txn))):
            APIClient().post('/api/wallet/dischub/callback/', {'order_id': txn.reference}, format='json')
        self.assertEqual(wallet_services.get_balance(self.player.id), D('25.00'))
        self.assertEqual(APIClient().post('/api/wallet/dischub/callback/', {'order_id': 'nope'}, format='json').status_code, 200)

    def test_card_is_embedded_and_innbucks_shows_code_and_qr(self):
        res, post = self._start(method='card', reply={**CREATED, 'zimswitch_status': 'ok'})
        self.assertEqual(post.call_args.kwargs['json']['payment_method'], 'zimswitch')
        ref = res.json()['reference']
        self.assertEqual(res.json()['embed_url'], f'https://dischub.co.zw/api/zimswitch/non/redirect/payment/to/{ref}')
        res, _ = self._start(method='innbucks', reply={**CREATED, 'code': '815510797', 'qrcode': 'iVBORw0KGgoAAAA='})
        self.assertIn('815510797', res.json()['instructions'])
        self.assertEqual(res.json()['qr_code'], 'iVBORw0KGgoAAAA=')
        res, _ = self._start(method='innbucks', reply={**CREATED, 'code': '1', 'qrcode': '<script>'})
        self.assertEqual(res.json()['qr_code'], '')

    def test_bad_input_is_refused_before_dischub(self):
        for kw in (dict(phone='123'), dict(method='usdt'), dict(method='onemoney')):
            res, post = self._start(**kw)
            self.assertEqual(res.status_code, 400, kw)
            post.assert_not_called()
        self.assertFalse(PaymentTransaction.objects.exists())

    def test_dischub_refusal_marks_failed(self):
        res, _ = self._start(reply={'status': 'failed', 'message': 'missing or invalid required keys in request data'})
        self.assertEqual(res.status_code, 502)
        self.assertIn('missing or invalid', res.json()['detail'])
        self.assertEqual(PaymentTransaction.objects.get().status, 'failed')
        with patch('apps.wallet.dischub.requests.post', return_value=_FakeResponse(ValueError('html'), 500)):
            res = self.api.post('/api/wallet/deposit/', {'amount': '5', 'method': 'ecocash', 'phone': '0771234567'}, format='json')
        self.assertEqual(res.status_code, 502)
        self.assertEqual(wallet_services.get_balance(self.player.id), D('0'))

    def test_not_configured_refuses_deposits_never_credits(self):
        with override_settings(DISCHUB_MERCHANT_EMAIL=''):
            res, post = self._start()
        self.assertEqual(res.status_code, 502)
        post.assert_not_called()
        self.assertEqual(wallet_services.get_balance(self.player.id), D('0'))

    def test_leftover_paynow_setting_never_falls_back_to_test_processor(self):
        with override_settings(PSP_PROVIDER='paynow', DISCHUB_API_KEY=''):
            self.assertTrue(payments.gateway_enabled())
            res, _ = self._start()
        self.assertNotEqual(res.status_code, 201)
        self.assertEqual(wallet_services.get_balance(self.player.id), D('0'))

    def test_sweep_leaves_old_paynow_payments_alone(self):
        old = PaymentTransaction.objects.create(reference='DEPOLDPAYNOW', player_id=self.player.id, provider='paynow',
                                                method='ecocash', amount=D('10'))
        PaymentTransaction.objects.filter(pk=old.pk).update(created_at=old.created_at.replace(year=2000))
        with patch('apps.wallet.dischub.requests.post') as post:
            payments.sweep_pending()
        post.assert_not_called()
        old.refresh_from_db()
        self.assertEqual(old.status, 'pending')

    def test_other_players_cannot_read_a_deposit(self):
        self._start()
        txn = PaymentTransaction.objects.get()
        _, other = _player('nosy_punter')
        api = APIClient()
        api.force_authenticate(other)
        self.assertEqual(api.get(f'/api/wallet/deposits/{txn.reference}/').status_code, 404)

    def test_wallet_lists_gateway_methods(self):
        self.assertEqual(self.api.get('/api/wallet/').json()['deposit_methods'], ['ecocash', 'innbucks', 'card'])
        self.assertEqual(self.api.get('/api/wallet/').json()['deposit_gateway'], 'dischub')
