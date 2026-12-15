"""Virtual football: five leagues of 20 teams playing simulated matches.

A season is a double round robin (38 rounds). A round is the 10 matches of one
league kicking off together; each match lasts two halves of `half_seconds`
real seconds (90 virtual minutes) and rounds follow each other with
`betting_seconds` of betting time in between. The score is drawn with a secure
random generator at kick-off, never before, so nobody (staff included) can know
it while bets are open.
"""
from decimal import Decimal

from django.db import models


class VirtualSettings(models.Model):
    """Operator settings (one row)."""
    enabled = models.BooleanField(default=True)
    # Real seconds per half (90 virtual minutes = two halves).
    half_seconds = models.PositiveSmallIntegerField(default=90)
    halftime_seconds = models.PositiveSmallIntegerField(default=0)
    # Betting time between the end of one round and the kick-off of the next.
    betting_seconds = models.PositiveSmallIntegerField(default=60)
    # How many future rounds per league are scheduled (and open for bets).
    rounds_ahead = models.PositiveSmallIntegerField(default=3)
    # Bookmaker margin built into the 1X2 prices.
    margin_percent = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal('8.00'))
    min_stake = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.10'))
    max_stake = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('100.00'))
    max_selections = models.PositiveSmallIntegerField(default=10)
    # Most one ticket can pay.
    max_payout = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal('5000.00'))
    # Goals per match on average (shapes how high-scoring games are).
    goals_per_match = models.DecimalField(max_digits=4, decimal_places=2, default=Decimal('2.70'))
    updated_at = models.DateTimeField(auto_now=True)

    @classmethod
    def load(cls) -> 'VirtualSettings':
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj

    @property
    def match_seconds(self) -> int:
        return 2 * self.half_seconds + self.halftime_seconds


class VirtualLeague(models.Model):
    code = models.SlugField(max_length=12, unique=True)
    name = models.CharField(max_length=60)
    country = models.CharField(max_length=40)
    color = models.CharField(max_length=9, default='#1D4ED8')
    sort_order = models.PositiveSmallIntegerField(default=0)
    is_paused = models.BooleanField(default=False)
    season = models.PositiveIntegerField(default=0)
    # This season's team order: it decides the whole round-robin fixture list.
    fixture_order = models.JSONField(default=list, blank=True)

    class Meta:
        ordering = ['sort_order', 'id']

    def __str__(self) -> str:
        return self.name


class VirtualTeam(models.Model):
    league = models.ForeignKey(VirtualLeague, on_delete=models.CASCADE, related_name='teams')
    name = models.CharField(max_length=60)
    short_name = models.CharField(max_length=4)
    # Team strength 1-100: decides the expected goals and so the prices.
    rating = models.PositiveSmallIntegerField(default=70)
    color = models.CharField(max_length=9, default='#1D4ED8')
    color2 = models.CharField(max_length=9, default='#FFFFFF')

    class Meta:
        ordering = ['league', 'name']

    def __str__(self) -> str:
        return self.name


class VirtualMatch(models.Model):
    class Status(models.TextChoices):
        SCHEDULED = 'scheduled', 'Scheduled'
        LIVE = 'live', 'Live'
        FINISHED = 'finished', 'Finished'
        VOID = 'void', 'Void'

    league = models.ForeignKey(VirtualLeague, on_delete=models.CASCADE, related_name='matches')
    season = models.PositiveIntegerField()
    round = models.PositiveSmallIntegerField()
    home = models.ForeignKey(VirtualTeam, on_delete=models.PROTECT, related_name='home_matches')
    away = models.ForeignKey(VirtualTeam, on_delete=models.PROTECT, related_name='away_matches')
    kickoff_at = models.DateTimeField(db_index=True)
    ends_at = models.DateTimeField()
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.SCHEDULED, db_index=True)
    odds_home = models.DecimalField(max_digits=6, decimal_places=2)
    odds_draw = models.DecimalField(max_digits=6, decimal_places=2)
    odds_away = models.DecimalField(max_digits=6, decimal_places=2)
    # Drawn at kick-off: [[minute, 'h'|'a'], ...] in minute order.
    goals = models.JSONField(default=list, blank=True)
    home_goals = models.PositiveSmallIntegerField(null=True, blank=True)
    away_goals = models.PositiveSmallIntegerField(null=True, blank=True)
    ht_home = models.PositiveSmallIntegerField(null=True, blank=True)
    ht_away = models.PositiveSmallIntegerField(null=True, blank=True)

    class Meta:
        ordering = ['kickoff_at', 'id']
        constraints = [
            models.UniqueConstraint(fields=['league', 'season', 'round', 'home'], name='virtual_match_unique_home'),
        ]
        indexes = [models.Index(fields=['league', 'season', 'round'])]

    def __str__(self) -> str:
        return f'{self.home} v {self.away}'

    @property
    def result(self) -> str:
        """'1', 'X' or '2' once finished."""
        if self.home_goals is None:
            return ''
        return '1' if self.home_goals > self.away_goals else '2' if self.away_goals > self.home_goals else 'X'


class VirtualTicket(models.Model):
    class Status(models.TextChoices):
        PENDING = 'pending', 'Pending'
        WON = 'won', 'Won'
        LOST = 'lost', 'Lost'
        VOID = 'void', 'Void'

    player = models.ForeignKey('accounts.Player', on_delete=models.PROTECT, related_name='virtual_tickets')
    code = models.CharField(max_length=12, unique=True)
    stake = models.DecimalField(max_digits=12, decimal_places=2)
    total_odds = models.DecimalField(max_digits=12, decimal_places=2)
    potential_win = models.DecimalField(max_digits=12, decimal_places=2)
    payout = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal('0'))
    status = models.CharField(max_length=8, choices=Status.choices, default=Status.PENDING, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    settled_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-created_at', '-id']


class VirtualLeg(models.Model):
    class Pick(models.TextChoices):
        HOME = '1', 'Home'
        DRAW = 'X', 'Draw'
        AWAY = '2', 'Away'

    class Result(models.TextChoices):
        PENDING = 'pending', 'Pending'
        WON = 'won', 'Won'
        LOST = 'lost', 'Lost'
        VOID = 'void', 'Void'

    ticket = models.ForeignKey(VirtualTicket, on_delete=models.CASCADE, related_name='legs')
    match = models.ForeignKey(VirtualMatch, on_delete=models.PROTECT, related_name='legs')
    pick = models.CharField(max_length=1, choices=Pick.choices)
    odds = models.DecimalField(max_digits=6, decimal_places=2)
    result = models.CharField(max_length=8, choices=Result.choices, default=Result.PENDING)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['ticket', 'match'], name='virtual_leg_one_per_match')]
