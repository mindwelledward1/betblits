"""Matches stuck as "live" are cleared automatically, and staff can clear them by hand."""
from datetime import timedelta
from decimal import Decimal as D

from django.contrib.auth.models import User
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.sportsbook import services as sb
from apps.sportsbook.models import Event, LiveTradingSettings


def _ev(name, minutes_ago, **kw):
    kw.setdefault('provider', 'api-football')
    kw.setdefault('status', '2H')
    return Event.objects.create(name=name, odds=D('2'), is_open=True, live_main_open=True,
                                starts_at=timezone.now() - timedelta(minutes=minutes_ago), **kw)


class StaleLiveTests(TestCase):
    def setUp(self):
        now = timezone.now()
        self.fresh = _ev('Fresh', 60, live_seen_at=now - timedelta(seconds=40))
        self.odds_only = _ev('Odds only', 60, live_odds_at=now - timedelta(seconds=30))
        self.quiet = _ev('Feed dropped it', 70, live_seen_at=now - timedelta(minutes=20))
        self.future = _ev('Rescheduled', -14 * 24 * 60, status='SUSP', live_seen_at=now)
        self.too_long = _ev('Never ended', 200, live_seen_at=now)
        self.manual = _ev('Added by hand', 60, provider='manual')
        self.just_started = _ev('Kicked off', 5)

    def test_automatic_clearing(self):
        self.assertEqual(sb.end_stale_live_matches(), 3)
        state = {e.name: (e.status, e.is_open) for e in Event.objects.all()}
        for name in ('Feed dropped it', 'Rescheduled', 'Never ended'):
            self.assertEqual(state[name], ('NR', False), name)
        for name in ('Fresh', 'Odds only', 'Added by hand', 'Kicked off'):
            self.assertEqual(state[name][0], '2H', name)
        self.assertFalse(Event.objects.filter(sb.live_now()).filter(name='Feed dropped it').exists())

    def test_minutes_setting_and_off(self):
        cfg = LiveTradingSettings.load()
        cfg.stale_live_minutes = 30
        cfg.save()
        self.assertEqual(sb.end_stale_live_matches(), 2)  # 20 quiet minutes is under 30 now
        self.assertEqual(Event.objects.get(pk=self.quiet.pk).status, '2H')
        cfg.stale_live_minutes = 0
        cfg.save()
        self.assertEqual(sb.end_stale_live_matches(), 0)

    def test_admin_clears_stale_and_single_matches(self):
        staff = User.objects.create_user('boss', password='x-pass-123', is_staff=True)
        api = APIClient()
        api.force_authenticate(staff)
        listed = api.get('/api/admin/sportsbook/events/clear-stale-live/').json()
        self.assertEqual(listed['count'], 3)
        self.assertEqual(api.post('/api/admin/sportsbook/events/clear-stale-live/').json(), {'cleared': 3})
        r = api.post(f'/api/admin/sportsbook/events/{self.fresh.pk}/clear-live/')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(Event.objects.get(pk=self.fresh.pk).status, 'NR')
        self.assertEqual(api.post(f'/api/admin/sportsbook/events/{self.fresh.pk}/clear-live/').status_code, 409)
        r = api.put('/api/admin/sportsbook/live-trading/', {'stale_live_minutes': 25}, format='json')
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(LiveTradingSettings.load().stale_live_minutes, 25)
