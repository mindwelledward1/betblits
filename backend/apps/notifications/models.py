from django.db import models


class Notification(models.Model):
    class Kind(models.TextChoices):
        BET_WON = 'bet_won', 'Bet won'
        BET_LOST = 'bet_lost', 'Bet lost'
        DEPOSIT_CONFIRMED = 'deposit_confirmed', 'Deposit confirmed'
        WITHDRAWAL_PROCESSED = 'withdrawal_processed', 'Withdrawal processed'
        BONUS_CREDITED = 'bonus_credited', 'Bonus credited'
        PROMO_EXPIRING = 'promo_expiring', 'Promotion expiring soon'
        ACCOUNT_ALERT = 'account_alert', 'Account alert'

    player_id = models.IntegerField(db_index=True)
    kind = models.CharField(max_length=30, choices=Kind.choices)
    title = models.CharField(max_length=120)
    body = models.TextField(blank=True)
    read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [models.Index(fields=['player_id', 'read'])]


class PushKeys(models.Model):
    """The site's web-push (VAPID) key pair, made on first use (one row)."""
    public_key = models.TextField()
    private_key = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)


class PushSubscription(models.Model):
    """A phone or browser that turned notifications on (the BetBlits app or the site)."""
    player_id = models.IntegerField(null=True, blank=True, db_index=True)
    endpoint = models.URLField(max_length=1000, unique=True)
    p256dh = models.CharField(max_length=200)
    auth = models.CharField(max_length=100)
    user_agent = models.CharField(max_length=300, blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)
    last_ok_at = models.DateTimeField(null=True, blank=True)


class PushBroadcast(models.Model):
    """A message staff sent to everyone with notifications on."""
    title = models.CharField(max_length=80)
    body = models.CharField(max_length=240)
    url = models.CharField(max_length=300, blank=True, default='')
    sent_by = models.CharField(max_length=150, blank=True, default='')
    recipients = models.PositiveIntegerField(default=0)
    delivered = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
