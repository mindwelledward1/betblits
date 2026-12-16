from django.db import models


class DepositBonus(models.Model):
    """A deposit promotion tier: a deposit between `min_deposit` and
    `max_deposit` (inclusive; no max = and above) earns `percent` of it as
    bonus money, capped at `max_bonus` (0 = no cap), which must be wagered
    `wagering_multiplier` times before it can be withdrawn. When several tiers
    match a deposit, the one giving the biggest bonus wins (one per deposit)."""

    class Limit(models.TextChoices):
        EVERY = 'every', 'Every deposit'
        DAILY = 'daily', 'Once a day'
        ONCE = 'once', 'Once per player'

    class Reward(models.TextChoices):
        CASH = 'cash', 'Cash to wallet'
        FREEBET = 'freebet', 'Free bets'

    name = models.CharField(max_length=80)
    reward = models.CharField(max_length=10, choices=Reward.choices, default=Reward.FREEBET)
    freebet_count = models.PositiveSmallIntegerField(default=0)
    freebet_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    freebet_max_win = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    freebet_min_odds = models.DecimalField(max_digits=6, decimal_places=2, default=1.5)
    # Most matches (teams) on one free-bet ticket; 0 = no limit.
    freebet_max_legs = models.PositiveSmallIntegerField(default=0)
    freebet_days = models.PositiveSmallIntegerField(default=7)
    active = models.BooleanField(default=True)
    min_deposit = models.DecimalField(max_digits=12, decimal_places=2)
    max_deposit = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    percent = models.DecimalField(max_digits=6, decimal_places=2, default=0)
    max_bonus = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    wagering_multiplier = models.DecimalField(max_digits=5, decimal_places=2, default=5)
    limit = models.CharField(max_length=10, choices=Limit.choices, default=Limit.EVERY)
    starts_at = models.DateTimeField(null=True, blank=True)
    ends_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'promotions_deposit_bonus'
        ordering = ['min_deposit', 'pk']

    def __str__(self) -> str:
        if self.reward == self.Reward.FREEBET:
            return f'{self.name} ({self.freebet_count} x {self.freebet_amount} free bets from {self.min_deposit})'
        return f'{self.name} ({self.percent}% from {self.min_deposit})'
