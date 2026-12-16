from decimal import Decimal

from django.db import models


class CashoutSettings(models.Model):
    """Operator controls for cash-out (one row, edited in the admin console)."""
    enabled = models.BooleanField(default=True)
    allow_partial = models.BooleanField(default=True)
    in_play = models.BooleanField(default=True, help_text='Offer cash-out while matches are being played.')
    # Taken off the fair value of the ticket at current prices (the company's deduction).
    margin_percent = models.DecimalField(max_digits=5, decimal_places=2, default=10)
    # Offers below this are not shown, and partial cash-outs can't go below it.
    min_amount = models.DecimalField(max_digits=10, decimal_places=2, default=1)
    # -- house protection (cashout.py). Every rule leans towards the house. --
    # The deduction on tickets with a match in play.
    live_margin_percent = models.DecimalField(max_digits=5, decimal_places=2, default=10)
    # An offer never goes above this share of what the ticket could still win (100 = no cap).
    max_percent_of_win = models.PositiveSmallIntegerField(default=100)
    # The most one cash-out pays (0 = no cap).
    max_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    # No cash-out until a ticket has been placed this long (stops bet-and-cash-out tricks).
    min_seconds_after_bet = models.PositiveSmallIntegerField(default=0)
    # No in-play cash-out from this match minute (0 = the live closing minute).
    live_until_minute = models.PositiveSmallIntegerField(default=0)
    # In play, a cash-out waits this long, then is priced again; a goal meanwhile cancels it.
    live_delay_seconds = models.PositiveSmallIntegerField(default=3)
    # Accounts under fraud review can't cash out.
    block_flagged_players = models.BooleanField(default=True)
    allow_singles = models.BooleanField(default=True)
    allow_multiples = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'sportsbook_cashout_settings'

    @classmethod
    def load(cls) -> 'CashoutSettings':
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj


class LiveTradingSettings(models.Model):
    """Operator controls for in-play betting (one row). See live_guard for the rules.

    Defaults follow common bookmaker practice: live betting closes at 75', prices
    older than 45 seconds lock the match, a goal or a red card locks it for 60
    seconds, a 2-goal lead locks the leading team's options, nothing under 1.15
    is offered in play, and every live bet waits 5 seconds before acceptance."""
    # Master switch for in-play betting.
    live_enabled = models.BooleanField(default=True)
    # Closing minute: live betting on a match closes at this match minute.
    lock_minute = models.PositiveSmallIntegerField(default=75)
    # Market kinds (Market.Kind values) that stay open after the closing minute,
    # until late_minute. Empty = everything closes at lock_minute.
    late_market_kinds = models.JSONField(default=list, blank=True)
    late_minute = models.PositiveSmallIntegerField(default=88)
    # Prices out of date: no new live odds for this many seconds locks the match
    # ("Prices are being updated") until fresh odds arrive.
    live_price_grace_seconds = models.PositiveSmallIntegerField(default=45)
    # Goal and red card: the whole match locks for this many seconds, then
    # reopens by itself with new prices (0 = off).
    betstop_seconds = models.PositiveSmallIntegerField(default=60)
    redcard_lock_seconds = models.PositiveSmallIntegerField(default=60)
    # A "live" match the feed hasn't reported for this many minutes is cleared
    # (ended, no result) so it stops showing as live. 0 = off.
    stale_live_minutes = models.PositiveSmallIntegerField(default=15)
    # Big lead: a team ahead by this many goals or more has its winning options
    # locked (its win, double chances that include it, draw no bet on it). 0 = off.
    big_lead_goals = models.PositiveSmallIntegerField(default=2)
    # Lowest odds offered in play: any live price below this is locked (0 = off).
    live_min_odds = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal('1.15'))
    # Safety delay: an in-play bet is re-checked this many seconds after it's placed.
    accept_delay_seconds = models.PositiveSmallIntegerField(default=5)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'sportsbook_live_trading_settings'

    CACHE_KEY = 'sportsbook:live-trading-settings'

    @classmethod
    def load(cls) -> 'LiveTradingSettings':
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj

    @classmethod
    def current(cls) -> 'LiveTradingSettings':
        """load() for hot paths (every event on a board): cached for a few
        seconds and dropped whenever the settings are saved."""
        from django.core.cache import cache
        obj = cache.get(cls.CACHE_KEY)
        if obj is None:
            obj = cls.load()
            cache.set(cls.CACHE_KEY, obj, 5)
        return obj

    def save(self, *args, **kwargs):
        from django.core.cache import cache
        super().save(*args, **kwargs)
        cache.delete(self.CACHE_KEY)


class Cashout(models.Model):
    """One cash-out taken on a single bet or an accumulator slip. Its id keys
    the wallet credit, so a retried request can never pay twice."""
    bet = models.ForeignKey('Bet', null=True, blank=True, on_delete=models.CASCADE, related_name='cashouts')
    slip = models.ForeignKey('BetSlip', null=True, blank=True, on_delete=models.CASCADE, related_name='cashouts')
    player_id = models.BigIntegerField(db_index=True)
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    stake_portion = models.DecimalField(max_digits=12, decimal_places=2)
    full = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'sportsbook_cashout'
        ordering = ['-created_at']

    def __str__(self) -> str:
        target = f'bet {self.bet_id}' if self.bet_id else f'slip {self.slip_id}'
        return f'Cash-out {self.amount} on {target}'
