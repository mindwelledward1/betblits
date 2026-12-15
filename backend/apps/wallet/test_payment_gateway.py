"""DisCHub settings and the live gateway, set from the admin console."""
from __future__ import annotations

from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from apps.accounts.models import AuditLog
from apps.wallet import dischub, payments
from apps.wallet.models import PaymentGateway, PaymentTransaction
from apps.wallet.test_dischub import CREATED, EMAIL, KEY, _FakeResponse, _player

NO_ENV = override_settings(PSP_PROVIDER='stub', DISCHUB_API_KEY='', DISCHUB_MERCHANT_EMAIL='',
                           DISCHUB_RECIPIENT_NAME='', DISCHUB_CALLBACK_URL='', FRONTEND_URL='https://betblits.test')


@NO_ENV
class GatewaySettingsTests(TestCase):
    def setUp(self):
        self.api = APIClient()
        self.api.force_authenticate(User.objects.create_superuser('payops', 'p@example.com', 'pw'))

    def put(self, **body):
        return self.api.put('/api/admin/payment-gateway/', body, format='json')

    def test_saved_settings_switch_dischub_on(self):
        res = self.put(dischub_api_key=KEY, dischub_merchant_email=EMAIL, dischub_recipient_name='BetBlits',
                       provider='dischub')
        self.assertEqual(res.status_code, 200, res.data)
        self.assertEqual(res.data['provider'], 'dischub')
        self.assertTrue(res.data['dischub']['configured'])
        self.assertEqual(res.data['dischub']['key_hint'], f'••••{KEY[-4:]}')
        self.assertNotIn(KEY, str(res.data))  # the key never comes back
        self.assertEqual(res.data['dischub']['callback_url'], 'https://betblits.test/api/wallet/dischub/callback/')
        self.assertTrue(payments.gateway_enabled())
        self.assertEqual(dischub.get_config().api_key, KEY)
        self.assertTrue(AuditLog.objects.filter(event_type='payment_settings').exists())

    def test_dischub_without_settings_is_saved_with_a_warning_and_refuses_deposits(self):
        res = self.put(provider='dischub')
        self.assertEqual(res.status_code, 200)
        self.assertIn('Deposits are refused', res.data['warning'])
        self.assertTrue(payments.gateway_enabled())
        self.assertFalse(dischub.is_configured())

    def test_switching_to_test_processor_needs_confirmation(self):
        self.put(dischub_api_key=KEY, dischub_merchant_email=EMAIL, provider='dischub')
        self.assertEqual(self.put(provider='stub').status_code, 400)
        self.assertTrue(payments.gateway_enabled())
        self.assertEqual(self.put(provider='stub', confirm_test_mode=True).status_code, 200)
        self.assertFalse(payments.gateway_enabled())

    def test_blank_admin_fields_fall_back_to_server_env(self):
        with override_settings(PSP_PROVIDER='dischub', DISCHUB_API_KEY='env-key-12345678', DISCHUB_MERCHANT_EMAIL=EMAIL):
            data = self.api.get('/api/admin/payment-gateway/').data
            self.assertEqual(data['provider'], 'dischub')
            self.assertTrue(data['dischub']['from_server']['api_key'])
            self.put(dischub_merchant_email='other@example.com')
            self.assertEqual(dischub.get_config().merchant_email, 'other@example.com')
            self.assertEqual(dischub.get_config().api_key, 'env-key-12345678')

    def test_validation(self):
        self.assertEqual(self.put(dischub_merchant_email='not-an-email').status_code, 400)
        self.assertEqual(self.put(dischub_api_key='has spaces in it').status_code, 400)
        self.put(dischub_api_key=KEY)
        self.assertEqual(self.put(clear_key=True).status_code, 200)
        self.assertEqual(dischub.get_config().api_key, '')

    def test_connection_test(self):
        self.assertFalse(self.api.post('/api/admin/payment-gateway/test/').data['ok'])
        self.put(dischub_api_key=KEY, dischub_merchant_email=EMAIL)
        no_order = {'status': 'failed', 'message': 'no order found matching the provided order_id and recipient'}
        with patch('apps.wallet.dischub.requests.post', return_value=_FakeResponse(no_order)) as post:
            res = self.api.post('/api/admin/payment-gateway/test/')
        self.assertTrue(res.data['ok'])
        self.assertIn('Connected', res.data['message'])
        self.assertEqual(post.call_args.args[0], dischub.STATUS_URL)  # no order is created
        self.assertFalse(PaymentTransaction.objects.exists())
        bad = {'message': 'missing or invalid required keys in request data'}
        with patch('apps.wallet.dischub.requests.post', return_value=_FakeResponse(bad)):
            res = self.api.post('/api/admin/payment-gateway/test/')
        self.assertFalse(res.data['ok'])
        self.assertIn('merchant email', res.data['error'])
        with patch('apps.wallet.dischub.requests.post', return_value=_FakeResponse({'detail': 'Invalid API key'}, 401)):
            res = self.api.post('/api/admin/payment-gateway/test/')
        self.assertFalse(res.data['ok'])

    def test_players_cannot_read_or_change_it(self):
        _, user = _player('peeker')
        api = APIClient()
        api.force_authenticate(user)
        self.assertEqual(api.get('/api/admin/payment-gateway/').status_code, 403)
        self.assertEqual(api.put('/api/admin/payment-gateway/', {'provider': 'stub'}, format='json').status_code, 403)


@NO_ENV
class DepositWithSavedSettingsTests(TestCase):
    def test_deposit_goes_to_dischub_with_admin_settings(self):
        PaymentGateway.objects.create(pk=1, provider='dischub', dischub_api_key=KEY, dischub_merchant_email=EMAIL)
        _, user = _player('saved_creds')
        api = APIClient()
        api.force_authenticate(user)
        with patch('apps.wallet.dischub.requests.post', return_value=_FakeResponse(CREATED)) as post:
            res = api.post('/api/wallet/deposit/', {'amount': '10', 'method': 'ecocash', 'phone': '0771234567'}, format='json')
        self.assertEqual(res.status_code, 202, res.data)
        self.assertEqual(post.call_args.kwargs['headers']['X-Api-Key'], KEY)
        # No name saved: the EcoCash prompt shows the site name.
        self.assertEqual(post.call_args.kwargs['json']['recipient_name'], 'BetBlits')
