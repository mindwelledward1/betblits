from django.db import models


class FreeBet(models.Model):
    """A free-bet ticket a player holds (from a deposit promotion). The player
    uses it on a sports ticket (single or multiple) or an Aviator round: the
    stake (`amount`) costs nothing, the stake is never paid back, and a win
    pays only the profit — capped at `max_win` (0 = no cap) — into Winnings.
    A ticket whose bet is voided or rejected comes back AVAILABLE."""

    class Status(models.TextChoices):
        AVAILABLE = 'available', 'Available'
        USED = 'used', 'Used'
        EXPIRED = 'expired', 'Expired'

    class UsedOn(models.TextChoices):
        NONE = '', 'Not used'
        SPORTS = 'sports', 'Sports ticket'
        AVIATOR = 'aviator', 'Aviator'

    player_id = models.BigIntegerField(db_index=True)
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    max_win = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    # Sports tickets only: the ticket's (combined) odds must be at least this.
    min_odds = models.DecimalField(max_digits=6, decimal_places=2, default=1)
    max_legs = models.PositiveSmallIntegerField(default=0)  # most matches on the ticket; 0 = no limit
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.AVAILABLE, db_index=True)
    expires_at = models.DateTimeField()
    used_on = models.CharField(max_length=8, choices=UsedOn.choices, default='', blank=True)
    used_at = models.DateTimeField(null=True, blank=True)
    # The promotion claim that gave it (one claim can give several tickets).
    claim = models.ForeignKey('promotions.PromotionClaim', null=True, blank=True, on_delete=models.SET_NULL,
                              related_name='free_bets')
    name = models.CharField(max_length=80, blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'promotions_free_bet'
        ordering = ['expires_at', 'id']
        indexes = [models.Index(fields=['player_id', 'status'])]
        constraints = [
            models.CheckConstraint(check=models.Q(amount__gt=0), name='free_bet_amount_positive'),
            models.CheckConstraint(check=models.Q(max_win__gte=0), name='free_bet_max_win_not_negative'),
        ]

    def __str__(self) -> str:
        return f'free bet {self.amount} (player {self.player_id}, {self.status})'
