from datetime import timedelta

from django.core.cache import cache
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.sportsbook.models import Event


class SportCountsTests(TestCase):
    def setUp(self):
        cache.delete('sportsbook:sport-counts')
        soon = timezone.now() + timedelta(hours=2)
        Event.objects.create(name='A v B', sport='football', starts_at=soon)
        Event.objects.create(name='C v D', sport='football', starts_at=soon)
        Event.objects.create(name='E v F', sport='tennis', starts_at=soon)
        # Not counted: unpriced, closed, long finished.
        Event.objects.create(name='G v H', sport='tennis', starts_at=soon, has_odds=False)
        Event.objects.create(name='I v J', sport='basketball', starts_at=soon, is_open=False)
        Event.objects.create(name='K v L', sport='basketball', starts_at=timezone.now() - timedelta(days=2))

    def test_counts_bettable_matches_per_sport_in_one_public_call(self):
        res = APIClient().get('/api/events/sport-counts/')
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json(), {'football': 2, 'tennis': 1})
