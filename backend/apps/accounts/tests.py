"""accounts tests — registration, auth, responsible gambling."""
from __future__ import annotations

from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase
from rest_framework import status
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from apps.accounts import services as account_services
from apps.accounts.models import Player
from apps.wallet import services as wallet_services

User = get_user_model()


def _make_player(username='testplayer', email='test@example.com', password='Passw0rd!', balance=Decimal('1000.00')):
    """Helper: create user + player + wallet."""
    player = account_services.register_player(
        username=username, email=email, password=password, currency='USD',
    )
    if balance > 0:
        wallet_services.credit(
            player_id=player.id, amount=balance, kind='deposit',
            idempotency_key=f'setup:deposit:{player.id}',
        )
    return player


class RegisterTests(TestCase):
    """Sign-up is full name, phone number and password."""

    def setUp(self):
        cache.clear()  # signup is rate limited per IP; start each test with a clean slate
        self.client = APIClient()

    def _register(self, **extra):
        body = {'full_name': 'Tendai Moyo', 'phone': '0771234567', 'password': 'Str0ngPass!', 'accept_terms': True}
        return self.client.post('/api/auth/register/', {**body, **extra}, format='json')

    def test_register_creates_player_and_wallet(self):
        resp = self._register()
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED, resp.content)
        player = Player.objects.get(phone='+263771234567')
        self.assertEqual(player.full_name, 'Tendai Moyo')
        self.assertEqual(player.email, '')
        self.assertTrue(player.username.startswith('tendai'))
        self.assertFalse(resp.data['needs_details'])
        self.assertEqual(wallet_services.get_balance(player.id), Decimal('0.00'))

    def test_same_phone_in_any_form_is_refused(self):
        self.assertEqual(self._register().status_code, 201)
        for phone in ('+263 77 123 4567', '263771234567', '771234567'):
            resp = self._register(phone=phone, full_name='Someone Else')
            self.assertEqual(resp.status_code, 400)
            self.assertIn('phone', resp.data)
        self.assertEqual(Player.objects.filter(phone='+263771234567').count(), 1)

    def test_register_requires_terms_acceptance(self):
        for extra in ({'accept_terms': None}, {'accept_terms': False}):
            body = {'full_name': 'Terms Person', 'phone': '0772000000', 'password': 'Str0ngPass!', **extra}
            body = {k: v for k, v in body.items() if v is not None}
            resp = self.client.post('/api/auth/register/', body, format='json')
            self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)
            self.assertIn('accept_terms', resp.data)
        self.assertFalse(Player.objects.filter(phone='+263772000000').exists())

    def test_register_reports_field_errors(self):
        resp = self._register(full_name=' ', phone='12', currency='ZZZ')
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(set(resp.data), {'full_name', 'phone', 'currency'})
        resp = self._register(password='12345678')
        self.assertIn('password', resp.data)

    def test_register_with_unknown_referral_still_succeeds(self):
        resp = self._register(ref='NOSUCHCODE')
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)


class LoginLogoutTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.player = _make_player()
        account_services.update_login_details(self.player, phone='0771112222', full_name='Test Player')

    def test_login_with_phone_in_any_form(self):
        for phone in ('0771112222', '+263771112222', '263 77 111 2222'):
            resp = self.client.post('/api/auth/login/', {'username': phone, 'password': 'Passw0rd!'}, format='json')
            self.assertEqual(resp.status_code, status.HTTP_200_OK, phone)
            self.assertIn('access', resp.data)
            self.assertIn('refresh', resp.data)
        wrong = self.client.post('/api/auth/login/', {'username': '0771112222', 'password': 'nope'}, format='json')
        self.assertEqual(wrong.status_code, 401)

    def test_username_and_email_no_longer_work_once_a_phone_is_set(self):
        for given in ('testplayer', 'test@example.com'):
            resp = self.client.post('/api/auth/login/', {'username': given, 'password': 'Passw0rd!'}, format='json')
            self.assertEqual(resp.status_code, 401, given)

    def test_logout_blacklists_token(self):
        login = self.client.post('/api/auth/login/', {
            'username': '0771112222', 'password': 'Passw0rd!',
        }, format='json')
        access = login.data['access']
        refresh = login.data['refresh']

        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {access}')
        resp = self.client.post('/api/auth/logout/', {'refresh': refresh}, format='json')
        self.assertEqual(resp.status_code, status.HTTP_204_NO_CONTENT)

        # Using the same refresh token again should fail (blacklisted).
        resp2 = self.client.post('/api/auth/refresh/', {'refresh': refresh}, format='json')
        self.assertNotEqual(resp2.status_code, status.HTTP_200_OK)


class OldAccountDetailsTests(TestCase):
    """Accounts from before phone login: log in the old way once, then add the details."""

    def setUp(self):
        cache.clear()
        self.player = _make_player(username='oldtimer', email='old@example.com')
        self.client = APIClient()

    def test_old_player_logs_in_with_username_then_adds_details(self):
        login = self.client.post('/api/auth/login/', {'username': 'oldtimer', 'password': 'Passw0rd!'}, format='json')
        self.assertEqual(login.status_code, 200)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {login.data['access']}")
        self.assertTrue(self.client.get('/api/players/me/').data['needs_details'])

        bad = self.client.post('/api/players/me/details/', {'full_name': 'Old Timer', 'phone': '12', 'password': 'NewPass123!'},
                               format='json')
        self.assertEqual(bad.status_code, 400)
        self.assertIn('phone', bad.data)
        ok = self.client.post('/api/players/me/details/', {'full_name': 'Old Timer', 'phone': '0779998888',
                                                           'password': 'NewPass123!'}, format='json')
        self.assertEqual(ok.status_code, 200, ok.content)
        self.assertFalse(ok.data['needs_details'])

        fresh = APIClient()
        self.assertEqual(fresh.post('/api/auth/login/', {'username': '0779998888', 'password': 'NewPass123!'},
                                    format='json').status_code, 200)
        self.assertEqual(fresh.post('/api/auth/login/', {'username': 'oldtimer', 'password': 'NewPass123!'},
                                    format='json').status_code, 401)

    def test_phone_already_used_by_someone_else(self):
        other = _make_player(username='other1', email='o1@example.com')
        account_services.update_login_details(other, phone='0775550000')
        self.client.force_authenticate(self.player.user)
        res = self.client.post('/api/players/me/details/', {'full_name': 'Old Timer', 'phone': '+263775550000',
                                                            'password': 'NewPass123!'}, format='json')
        self.assertEqual(res.status_code, 400)
        self.assertIn('phone', res.data)


class AdminLoginDetailsTests(TestCase):
    def setUp(self):
        self.player = _make_player(username='forgetful', email='f@example.com')
        self.staff = User.objects.create_user('support1', 's@example.com', 'x', is_staff=True)
        self.admin = APIClient()
        self.admin.force_authenticate(self.staff)

    def test_staff_change_username_phone_name_and_password(self):
        url = f'/api/players/{self.player.id}/login-details/'
        res = self.admin.post(url, {'username': 'Remembered', 'full_name': 'Rudo Banda', 'phone': '0713334444',
                                    'password': 'Fresh-pass-99'}, format='json')
        self.assertEqual(res.status_code, 200, res.content)
        self.player.refresh_from_db()
        self.assertEqual((self.player.username, self.player.full_name, self.player.phone),
                         ('remembered', 'Rudo Banda', '+263713334444'))
        self.assertEqual(self.player.user.username, 'remembered')
        login = APIClient().post('/api/auth/login/', {'username': '0713334444', 'password': 'Fresh-pass-99'}, format='json')
        self.assertEqual(login.status_code, 200)

    def test_only_sent_fields_change_and_bad_input_is_refused(self):
        url = f'/api/players/{self.player.id}/login-details/'
        self.assertEqual(self.admin.post(url, {}, format='json').status_code, 400)
        self.assertEqual(self.admin.post(url, {'password': 'short'}, format='json').status_code, 400)
        res = self.admin.post(url, {'password': 'Another-pass-1'}, format='json')
        self.assertEqual(res.status_code, 200)
        self.player.refresh_from_db()
        self.assertEqual(self.player.username, 'forgetful')
        self.assertTrue(self.player.user.check_password('Another-pass-1'))

    def test_players_cannot_use_it(self):
        other = _make_player(username='nosy', email='n@example.com')
        c = APIClient()
        c.force_authenticate(other.user)
        res = c.post(f'/api/players/{self.player.id}/login-details/', {'password': 'Hijack-pass-1'}, format='json')
        self.assertIn(res.status_code, (403, 404))


class PlayerMeTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.player = _make_player()
        refresh = RefreshToken.for_user(self.player.user)
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {str(refresh.access_token)}')

    def test_me_endpoint_returns_player(self):
        resp = self.client.get('/api/players/me/')
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(resp.data['username'], 'testplayer')


class ResponsibleGamblingTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.player = _make_player()
        refresh = RefreshToken.for_user(self.player.user)
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {str(refresh.access_token)}')

    def test_set_deposit_limit(self):
        resp = self.client.patch('/api/players/me/rg/', {'deposit_limit_daily': '50.00'}, format='json')
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(resp.data['deposit_limit_daily'], '50.00')

    def test_deposit_limit_enforced(self):
        account_services.set_deposit_limit(self.player.id, '50.00')
        resp = self.client.post('/api/wallet/deposit/', {'amount': '100.00'}, format='json')
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)

    def test_self_exclude_blocks_deposit(self):
        account_services.self_exclude(self.player.id)
        resp = self.client.post('/api/wallet/deposit/', {'amount': '10.00'}, format='json')
        self.assertEqual(resp.status_code, status.HTTP_403_FORBIDDEN)


class LoginIdentifierTests(TestCase):
    """Staff (and old players with no phone yet) still log in with username or email."""

    def test_staff_login_with_email_or_any_case_username(self):
        import secrets
        password = secrets.token_urlsafe(16)  # generated per run; test-only
        player = account_services.register_player(username='Mixed_Case', email='mc@example.com', password=password)
        player.user.is_staff = True
        player.user.save()
        account_services.update_login_details(player, phone='0770001111')
        client = APIClient()
        for identifier in ('mixed_case', 'MIXED_CASE', 'mc@example.com', 'MC@Example.com', '0770001111'):
            res = client.post('/api/auth/login/', {'username': identifier, 'password': password}, format='json')
            self.assertEqual(res.status_code, 200, identifier)
        res = client.post('/api/auth/login/', {'username': 'mc@example.com', 'password': 'wrong'}, format='json')
        self.assertEqual(res.status_code, 401)


class AdminPlayerListTests(TestCase):
    def test_search_filters_order_and_pages(self):
        from django.contrib.auth.models import User
        from rest_framework.test import APIClient

        from apps.accounts import services as account_services
        from apps.wallet import services as wallet_services

        for i in range(30):
            account_services.create_player(username=f'punter{i:02d}', email=f'p{i}@example.com')
        target = account_services.create_player(username='tendai_m', email='tendai@example.com')
        wallet_services.deposit(player_id=target.id, amount=__import__('decimal').Decimal('12.5'), idempotency_key='list:dep')
        api = APIClient()
        api.force_authenticate(User.objects.create_user('ops', 'o@example.com', 'x', is_staff=True))

        page = api.get('/api/players/').json()
        self.assertEqual((page['count'], len(page['results'])), (31, 25))
        self.assertEqual(page['results'][0]['username'], 'tendai_m')         # newest first
        self.assertEqual(page['results'][0]['balance'], '12.50')
        self.assertEqual(len(api.get('/api/players/', {'page': 2}).json()['results']), 6)
        self.assertEqual(len(api.get('/api/players/', {'page_size': 50}).json()['results']), 31)
        found = api.get('/api/players/', {'q': 'TENDAI'}).json()['results']
        self.assertEqual([p['username'] for p in found], ['tendai_m'])
        self.assertEqual([p['username'] for p in api.get('/api/players/', {'q': f'#{target.id}'}).json()['results']], ['tendai_m'])
        self.assertEqual(api.get('/api/players/', {'status': 'suspended'}).json()['count'], 0)


class AdminPlayerSortTests(TestCase):
    def test_highest_balance_first_unless_newest_asked(self):
        from django.contrib.auth.models import User

        rich = account_services.create_player(username='rich', email='rich@example.com')
        mid = account_services.create_player(username='mid', email='mid@example.com')
        account_services.create_player(username='broke', email='broke@example.com')
        wallet_services.deposit(player_id=rich.id, amount=Decimal('500'), idempotency_key='sort:rich')
        wallet_services.deposit(player_id=mid.id, amount=Decimal('20'), idempotency_key='sort:mid')
        api = APIClient()
        api.force_authenticate(User.objects.create_user('ops', 'o@example.com', 'x', is_staff=True))

        names = [p['username'] for p in api.get('/api/players/').json()['results']]
        self.assertEqual(names, ['rich', 'mid', 'broke'])
        newest = [p['username'] for p in api.get('/api/players/', {'sort': 'newest'}).json()['results']]
        self.assertEqual(newest, ['broke', 'mid', 'rich'])


class ClientIpTests(TestCase):
    def _ip(self, xff=None, remote='172.18.0.5', **settings):
        from django.test import RequestFactory

        from common.client_ip import client_ip

        meta = {'REMOTE_ADDR': remote}
        if xff is not None:
            meta['HTTP_X_FORWARDED_FOR'] = xff
        with self.settings(**settings):
            return client_ip(RequestFactory().get('/', **meta))

    def test_uses_the_address_our_proxy_saw_not_a_spoofed_header(self):
        self.assertEqual(self._ip('41.60.1.2'), '41.60.1.2')
        # The player sent "X-Forwarded-For: 8.8.8.8"; nginx appended their real address.
        self.assertEqual(self._ip('8.8.8.8, 41.60.1.2'), '41.60.1.2')
        self.assertEqual(self._ip('8.8.8.8, 41.60.1.2, 172.70.0.1', TRUSTED_PROXY_COUNT=2), '41.60.1.2')
        self.assertEqual(self._ip(None), '172.18.0.5')
        self.assertEqual(self._ip('41.60.1.2', TRUSTED_PROXY_COUNT=0), '172.18.0.5')
        self.assertIsNone(self._ip('not-an-ip'))

    def test_signup_and_login_record_the_device_ip_and_admin_can_filter_by_it(self):
        import secrets

        from django.contrib.auth.models import User

        password = secrets.token_urlsafe(16)
        client = APIClient(REMOTE_ADDR='172.18.0.5')
        for name, phone in (('Alt One', '0771000001'), ('Alt Two', '0771000002')):
            res = client.post('/api/auth/register/', {'full_name': name, 'phone': phone, 'password': password, 'accept_terms': True},
                              format='json', HTTP_X_FORWARDED_FOR='41.60.1.2')
            self.assertEqual(res.status_code, 201, res.content)
        res = client.post('/api/auth/login/', {'username': '0771000001', 'password': password},
                          format='json', HTTP_X_FORWARDED_FOR='41.60.1.2')
        self.assertEqual(res.status_code, 200)

        admin = APIClient()
        admin.force_authenticate(User.objects.create_user('ops', 'o@example.com', 'x', is_staff=True))
        rows = admin.get('/api/admin/audit-log/', {'ip': '41.60.1.2'}).json()['results']
        self.assertEqual(sorted(r['event_type'] for r in rows), ['login', 'register', 'register'])
        self.assertEqual(admin.get('/api/admin/audit-log/', {'ip': '172.18.0.5'}).json()['count'], 0)
