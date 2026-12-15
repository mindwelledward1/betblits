from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from .tokens import default_dark, default_light


class SiteTheme(models.Model):
    """The single, sitewide color theme. A singleton — always pk=1.

    `light`/`dark` are dicts keyed by the token names in `tokens.TOKEN_KEYS`,
    each a CSS color string. They're injected as CSS custom property
    overrides at request time (see apps/web's root layout), so every
    component that already consumes `var(--primary)` etc. picks up operator
    edits with no code changes.
    """
    light = models.JSONField(default=default_light)
    dark = models.JSONField(default=default_dark)
    updated_at = models.DateTimeField(auto_now=True)
    updated_by_username = models.CharField(max_length=150, blank=True)

    class Meta:
        db_table = 'branding_site_theme'

    def __str__(self) -> str:
        return 'Site theme'

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)

    @classmethod
    def load(cls) -> 'SiteTheme':
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj


class SiteIdentity(models.Model):
    """The single, sitewide brand identity. A singleton — always pk=1.

    `logo_url` blank means "no logo image configured" — consumers fall back
    to the default text/icon brand mark rather than rendering a broken <img>.
    """
    site_name = models.CharField(max_length=80, default='BetBlits')
    tagline = models.CharField(max_length=120, blank=True, default='Bet smart. Brag often.')
    logo_url = models.CharField(max_length=500, blank=True)
    license_text = models.TextField(
        blank=True,
        # Blank until the operator enters the licence they hold (Admin → Branding);
        # the site makes no licensing claim while it is empty.
        default='',
    )
    # International format, digits only (e.g. 263771234567). Blank hides the
    # site's WhatsApp support button.
    whatsapp_number = models.CharField(max_length=20, blank=True, default='')
    # Invite link to the operator's WhatsApp group or channel (https://chat.whatsapp.com/…
    # or https://whatsapp.com/channel/…). Blank hides the site's "Join our WhatsApp group" button.
    whatsapp_group_url = models.URLField(max_length=300, blank=True, default='')
    # Who players contract with, shown in the Terms, Privacy and other legal
    # pages. Blank fields fall back to neutral wording (never a [PLACEHOLDER]).
    legal_name = models.CharField(max_length=200, blank=True, default='')
    registered_address = models.CharField(max_length=300, blank=True, default='')
    support_email = models.EmailField(blank=True, default='')
    governing_law = models.CharField(max_length=120, blank=True, default='')
    dispute_body = models.CharField(max_length=200, blank=True, default='')
    # The small loading circle between pages on the website shows for at least this long.
    page_loader_seconds = models.DecimalField(max_digits=3, decimal_places=1, default=3,
                                              validators=[MinValueValidator(0), MaxValueValidator(5)])
    updated_at = models.DateTimeField(auto_now=True)
    updated_by_username = models.CharField(max_length=150, blank=True)

    class Meta:
        db_table = 'branding_site_identity'

    def __str__(self) -> str:
        return self.site_name

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)

    @classmethod
    def load(cls) -> 'SiteIdentity':
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj


class MaintenanceMode(models.Model):
    """Sitewide maintenance switch for the player website. A singleton — always pk=1.

    While it is active the player site shows a full-screen "under maintenance"
    page instead of its content. Staff edit it under Admin → Maintenance.

    `starts_at` empty: it starts as soon as it is switched on; otherwise it
    starts at that time. `ends_at` empty: it lasts until a staff member switches
    it off; otherwise the site reopens by itself at that time, and players see
    a countdown to it.
    """
    enabled = models.BooleanField(default=False)
    message = models.TextField(max_length=600, blank=True, default='')
    starts_at = models.DateTimeField(null=True, blank=True)
    ends_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)
    updated_by_username = models.CharField(max_length=150, blank=True)

    class Meta:
        db_table = 'branding_maintenance_mode'

    def __str__(self) -> str:
        return 'Maintenance mode'

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)

    @classmethod
    def load(cls) -> 'MaintenanceMode':
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj

    def state(self, now=None) -> str:
        """'off', 'scheduled' (switched on, start time still ahead), 'active' or
        'ended' (switched on, end time passed, so the site is open again)."""
        from django.utils import timezone
        now = now or timezone.now()
        if not self.enabled:
            return 'off'
        if self.ends_at and now >= self.ends_at:
            return 'ended'
        if self.starts_at and now < self.starts_at:
            return 'scheduled'
        return 'active'
