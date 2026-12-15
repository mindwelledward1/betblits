from django.contrib.auth.models import User
from django.test import TestCase
from rest_framework.test import APIClient


class WhatsAppNumberTests(TestCase):
    def setUp(self):
        self.api = APIClient()
        self.api.force_authenticate(User.objects.create_user('ops', 'o@example.com', 'x', is_staff=True))

    def test_number_is_stored_as_digits_and_public(self):
        res = self.api.patch('/api/branding/identity/', {'whatsapp_number': '+263 77-123 4567'}, format='json')
        self.assertEqual(res.status_code, 200)
        self.assertEqual(APIClient().get('/api/branding/identity/').json()['whatsapp_number'], '263771234567')

    def test_rejects_numbers_without_country_code_and_allows_blank(self):
        self.assertEqual(self.api.patch('/api/branding/identity/', {'whatsapp_number': '0771234'}, format='json').status_code, 400)
        self.assertEqual(self.api.patch('/api/branding/identity/', {'whatsapp_number': 'call me'}, format='json').status_code, 400)
        self.assertEqual(self.api.patch('/api/branding/identity/', {'whatsapp_number': ''}, format='json').status_code, 200)

    def test_group_link_accepts_only_whatsapp_invites(self):
        ok = 'https://chat.whatsapp.com/AbCdEf123456'
        self.assertEqual(self.api.patch('/api/branding/identity/', {'whatsapp_group_url': ok}, format='json').status_code, 200)
        self.assertEqual(APIClient().get('/api/branding/identity/').json()['whatsapp_group_url'], ok)
        self.assertEqual(self.api.patch('/api/branding/identity/', {
            'whatsapp_group_url': 'https://whatsapp.com/channel/0029VaAbC'}, format='json').status_code, 200)
        for bad in ('https://evil.example/chat.whatsapp.com/x', 'http://chat.whatsapp.com/AbC', 'javascript:alert(1)'):
            self.assertEqual(self.api.patch('/api/branding/identity/', {'whatsapp_group_url': bad}, format='json').status_code, 400, bad)
        self.assertEqual(self.api.patch('/api/branding/identity/', {'whatsapp_group_url': ''}, format='json').status_code, 200)


class NewLogoPaletteMigrationTests(TestCase):
    """0009 moves stored themes still on the old defaults; hand-edited sides stay."""

    def _run(self):
        import importlib
        from django.apps import apps
        importlib.import_module('apps.branding.migrations.0009_new_logo_palette').forwards(apps, None)

    def test_untouched_theme_moves_and_edited_side_is_kept(self):
        import importlib
        from apps.branding.models import SiteTheme
        from apps.branding.tokens import DEFAULT_DARK, DEFAULT_LIGHT
        mig = importlib.import_module('apps.branding.migrations.0009_new_logo_palette')
        edited_dark = {**mig.PREVIOUS_DARK, 'primary': '#123456'}
        theme = SiteTheme.objects.create(light=dict(mig.PREVIOUS_LIGHT), dark=edited_dark)
        self._run()
        theme.refresh_from_db()
        self.assertEqual(theme.light, DEFAULT_LIGHT)
        self.assertEqual(theme.dark, edited_dark)


class LegalIdentityTests(TestCase):
    def test_legal_details_are_editable_and_public(self):
        api = APIClient()
        api.force_authenticate(User.objects.create_user('ops', 'o@example.com', 'x', is_staff=True))
        body = {'legal_name': 'BetBlits (Pvt) Ltd', 'registered_address': '1 Main St, Harare',
                'support_email': 'support@example.com', 'governing_law': 'Zimbabwe', 'dispute_body': 'Lotteries and Gaming Board'}
        self.assertEqual(api.patch('/api/branding/identity/', body, format='json').status_code, 200)
        public = APIClient().get('/api/branding/identity/').json()
        self.assertEqual({k: public[k] for k in body}, body)
        self.assertEqual(api.patch('/api/branding/identity/', {'support_email': 'not-an-email'}, format='json').status_code, 400)


class MaintenanceModeTests(TestCase):
    def setUp(self):
        self.admin = APIClient()
        self.admin.force_authenticate(User.objects.create_user('ops', 'o@example.com', 'x', is_staff=True))

    def _public(self):
        return APIClient().get('/api/maintenance/').json()

    def test_off_by_default_and_staff_only(self):
        self.assertEqual(self._public()['active'], False)
        self.assertEqual(APIClient().put('/api/admin/maintenance/', {'enabled': True}, format='json').status_code, 401)
        player = APIClient()
        player.force_authenticate(User.objects.create_user('p', 'p@example.com', 'x'))
        self.assertEqual(player.put('/api/admin/maintenance/', {'enabled': True}, format='json').status_code, 403)
        self.assertEqual(self._public()['active'], False)

    def test_switch_on_and_off(self):
        res = self.admin.put('/api/admin/maintenance/', {'enabled': True, 'message': 'Upgrading our servers.'}, format='json')
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()['state'], 'active')
        public = self._public()
        self.assertTrue(public['active'])
        self.assertEqual(public['message'], 'Upgrading our servers.')
        self.assertEqual(self.admin.put('/api/admin/maintenance/', {'enabled': False}, format='json').status_code, 200)
        public = self._public()
        self.assertFalse(public['active'])
        self.assertNotIn('message', public)

    def test_scheduled_window_and_automatic_reopen(self):
        from datetime import timedelta
        from django.utils import timezone
        from apps.branding.models import MaintenanceMode
        now = timezone.now()
        start, end = now + timedelta(hours=1), now + timedelta(hours=3)
        res = self.admin.put('/api/admin/maintenance/', {
            'enabled': True, 'starts_at': start.isoformat(), 'ends_at': end.isoformat()}, format='json')
        self.assertEqual(res.status_code, 200)
        public = self._public()
        self.assertFalse(public['active'])
        self.assertTrue(public['scheduled'])
        m = MaintenanceMode.load()
        self.assertEqual(m.state(now + timedelta(hours=2)), 'active')
        self.assertEqual(m.state(now + timedelta(hours=4)), 'ended')

    def test_rejects_bad_times(self):
        from datetime import timedelta
        from django.utils import timezone
        now = timezone.now()
        bad_order = {'enabled': True, 'starts_at': (now + timedelta(hours=2)).isoformat(), 'ends_at': (now + timedelta(hours=1)).isoformat()}
        self.assertEqual(self.admin.put('/api/admin/maintenance/', bad_order, format='json').status_code, 400)
        past_end = {'enabled': True, 'starts_at': '', 'ends_at': (now - timedelta(minutes=5)).isoformat()}
        self.assertEqual(self.admin.put('/api/admin/maintenance/', past_end, format='json').status_code, 400)
        self.assertEqual(self.admin.put('/api/admin/maintenance/', {'ends_at': 'tomorrow'}, format='json').status_code, 400)
        self.assertFalse(self._public()['active'])
