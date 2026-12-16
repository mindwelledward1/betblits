"""accounts transport (DRF). Read shapes only; mutations go through services."""
from __future__ import annotations

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer

from apps.wallet import services as wallet_services

from . import utils
from .models import AuditLog, KYCSubmission, Player


class PlayerSerializer(serializers.ModelSerializer):
    # Balance/currency are owned by the wallet domain — derived, never stored here.
    balance = serializers.SerializerMethodField()
    currency = serializers.SerializerMethodField()
    # The three wallets: deposit, bonus, winnings (only winnings is withdrawable).
    wallets = serializers.SerializerMethodField()

    class Meta:
        model = Player
        fields = [
            'id', 'username', 'email', 'phone', 'full_name', 'needs_details', 'kyc_status', 'balance', 'currency', 'wallets',
            'created_at', 'avatar_url', 'loyalty_tier',
            'is_suspended', 'suspended_reason', 'suspended_at',
        ]
        # The legal name comes from KYC, not from profile edits.
        read_only_fields = ['full_name', 'phone']

    # Accounts from before phone login: the site asks for the missing details.
    needs_details = serializers.SerializerMethodField()

    def get_needs_details(self, obj: Player) -> bool:
        return not obj.phone or not (obj.full_name or '').strip()

    # Lists annotate the wallet in the same query (wallet_balance/wallet_currency);
    # otherwise it's looked up.
    def get_balance(self, obj: Player) -> str:
        if hasattr(obj, 'wallet_balance'):
            return f'{(obj.wallet_balance or 0):.2f}'
        return str(wallet_services.get_balance(obj.id))

    def get_wallets(self, obj: Player) -> dict[str, str]:
        if hasattr(obj, 'wallet_deposit'):
            return {b: f'{(getattr(obj, f"wallet_{b}") or 0):.2f}' for b in ('deposit', 'bonus', 'winnings')}
        return {b: str(v) for b, v in wallet_services.get_balances(obj.id).items()}

    def get_currency(self, obj: Player) -> str:
        if hasattr(obj, 'wallet_currency'):
            return obj.wallet_currency or 'USD'
        return wallet_services.get_currency(obj.id)


class RegisterSerializer(serializers.Serializer):
    """Sign-up with full name, phone number and password. Field-level errors so
    the form can show each one under its input."""
    full_name = serializers.CharField(max_length=150)
    phone = serializers.CharField(max_length=30)
    password = serializers.CharField(min_length=8, max_length=128, write_only=True, trim_whitespace=False)
    # Wallets are single-currency (USD) for now; anything else is rejected.
    currency = serializers.ChoiceField(choices=['USD'], default='USD')
    # The 18+ / terms attestation: required and must be true (it does not verify age).
    accept_terms = serializers.BooleanField(required=True)

    def validate_full_name(self, value: str) -> str:
        value = ' '.join(value.split())
        if len(value) < 2:
            raise serializers.ValidationError('Enter your full name.')
        return value

    def validate_phone(self, value: str) -> str:
        try:
            phone = utils.normalize_phone(value)
        except ValueError as exc:
            raise serializers.ValidationError(str(exc))
        if Player.objects.filter(phone=phone).exists():
            raise serializers.ValidationError('An account with this phone number already exists. Log in instead.')
        return phone

    def validate_accept_terms(self, value: bool) -> bool:
        if value is not True:
            raise serializers.ValidationError('You must confirm you are 18 or older and accept the terms.')
        return value

    def validate(self, attrs):
        try:
            validate_password(attrs['password'], user=get_user_model()(username=attrs['phone']))
        except DjangoValidationError as exc:
            raise serializers.ValidationError({'password': list(exc.messages)})
        return attrs


class KYCSubmissionSerializer(serializers.ModelSerializer):
    username = serializers.CharField(source='player.username', read_only=True)
    email = serializers.CharField(source='player.email', read_only=True)
    file_name = serializers.SerializerMethodField()

    def get_file_name(self, obj) -> str:
        return obj.file.name.rsplit('/', 1)[-1] if obj.file else ''

    class Meta:
        model = KYCSubmission
        fields = [
            'id', 'player', 'username', 'email', 'full_name', 'file_name', 'document_type', 'status',
            'rejection_reason', 'submitted_at', 'reviewed_at', 'reviewed_by_username',
        ]
        read_only_fields = fields


class KYCSubmitSerializer(serializers.Serializer):
    document_type = serializers.ChoiceField(choices=KYCSubmission.DocumentType.choices)
    full_name = serializers.CharField(max_length=150, trim_whitespace=True)
    file = serializers.FileField()


class KYCRejectSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=255)


class SuspendPlayerSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=255, allow_blank=True, default='')


class AdjustBalanceSerializer(serializers.Serializer):
    amount = serializers.DecimalField(max_digits=12, decimal_places=2)
    reason = serializers.CharField(max_length=255)
    # Which of the three wallets to adjust.
    wallet = serializers.ChoiceField(choices=['deposit', 'bonus', 'winnings'], default='winnings')


class AuditLogSerializer(serializers.ModelSerializer):
    # Recorded before nginx resolved visitor IPs behind Cloudflare: not the player's.
    ip_is_cloudflare = serializers.SerializerMethodField()

    class Meta:
        model = AuditLog
        fields = ['id', 'player_id', 'event_type', 'ip_address', 'ip_is_cloudflare', 'metadata', 'created_at']

    def get_ip_is_cloudflare(self, obj) -> bool:
        from common.cloudflare import is_cloudflare
        return bool(obj.ip_address) and is_cloudflare(obj.ip_address)
        read_only_fields = fields


def resolve_login(given: str) -> str:
    """The Django username to check the password against, for what was typed in
    the login form's phone field. Unknown input is returned as typed (and fails)."""
    from django.contrib.auth import get_user_model
    User = get_user_model()
    given = (given or '').strip()
    if not given:
        return given
    if utils.looks_like_phone(given):
        try:
            phone = utils.normalize_phone(given)
        except ValueError:
            phone = ''
        if phone:
            name = Player.objects.filter(phone=phone, user__isnull=False).values_list('user__username', flat=True).first()
            if name:
                return name
    lookup = {'email__iexact': given} if '@' in given else {'username__iexact': given}
    users = list(User.objects.filter(**lookup).select_related('player')[:2])
    if len(users) != 1:
        return given
    user = users[0]
    player = getattr(user, 'player', None)
    if user.is_staff or player is None or not player.phone:
        return user.username
    return '\x00no-username-login'   # this player has a phone: they must use it


class CustomTokenObtainPairSerializer(TokenObtainPairSerializer):
    @classmethod
    def get_token(cls, user):
        token = super().get_token(user)
        token['is_staff'] = user.is_staff
        token['is_superuser'] = user.is_superuser
        try:
            token['username'] = user.player.username
        except Exception:
            token['username'] = user.username
        return token

    def validate(self, attrs):
        # Players log in with their phone number. Staff, and players who signed up
        # before phone login and haven't added a number yet, can still use their
        # username (or email) until they do.
        attrs[self.username_field] = resolve_login(attrs.get(self.username_field) or '')
        data = super().validate(attrs)
        player = getattr(self.user, 'player', None)
        if player is not None and player.is_suspended and not self.user.is_staff:
            raise serializers.ValidationError('This account has been suspended. Contact support.')
        return data
