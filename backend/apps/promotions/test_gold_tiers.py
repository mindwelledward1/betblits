from decimal import Decimal as D

from django.test import TestCase

from apps.promotions.services import deposit_bonus_for
from apps.promotions.models.deposit_bonus import DepositBonus

import importlib

seed = importlib.import_module('apps.promotions.migrations.0018_gold_deposit_bonus')


class GoldTierTests(TestCase):
    def setUp(self):
        from django.apps import apps
        seed.add(apps, None)
        self.tiers = list(DepositBonus.objects.filter(name=seed.NAME))

    def test_ten_daily_free_bet_tiers(self):
        self.assertEqual(len(self.tiers), 10)
        for t in self.tiers:
            self.assertEqual((t.reward, t.limit, t.freebet_days, t.freebet_min_odds), ('freebet', 'daily', 1, D('1.50')))

    def test_deposit_picks_the_matching_tier(self):
        def got(amount):
            tier, _ = deposit_bonus_for(D(amount), self.tiers)
            return tier and (tier.freebet_count, tier.freebet_amount)
        self.assertEqual(got('1'), (1, D('0.50')))
        self.assertEqual(got('8.99'), (2, D('1.00')))
        self.assertEqual(got('99.00'), (7, D('1.00')))
        self.assertEqual(got('99.01'), (8, D('1.00')))
        self.assertEqual(got('250'), (9, D('1.00')))
        self.assertEqual(got('1000'), (1, D('1.00')))
        self.assertIsNone(got('0.99'))
