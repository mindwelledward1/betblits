from django.utils import timezone
from django.utils.dateparse import parse_datetime
from rest_framework import generics, status
from rest_framework.permissions import AllowAny, IsAdminUser
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import AuditLog
from apps.accounts.services import audit

from .models import MaintenanceMode, SiteIdentity, SiteTheme
from .serializers import SiteIdentitySerializer, SiteThemeSerializer


class SiteThemeView(generics.RetrieveUpdateAPIView):
    """GET /api/branding/theme/ — public, used by the site to render.

    PATCH /api/branding/theme/ — admin-only, edits the live sitewide theme.
    """
    serializer_class = SiteThemeSerializer

    def get_permissions(self):
        if self.request.method in ('PUT', 'PATCH'):
            return [IsAdminUser()]
        return [AllowAny()]

    def get_object(self):
        return SiteTheme.load()

    def perform_update(self, serializer):
        serializer.save(updated_by_username=self.request.user.username)
        audit(
            None,
            AuditLog.EventType.THEME_UPDATED,
            request=self.request,
            actor=self.request.user.username,
        )


class SiteIdentityView(generics.RetrieveUpdateAPIView):
    """GET /api/branding/identity/ — public, used by the site to render.

    PATCH /api/branding/identity/ — admin-only, edits the live site name/logo/license.
    """
    serializer_class = SiteIdentitySerializer

    def get_permissions(self):
        if self.request.method in ('PUT', 'PATCH'):
            return [IsAdminUser()]
        return [AllowAny()]

    def get_object(self):
        return SiteIdentity.load()

    def perform_update(self, serializer):
        serializer.save(updated_by_username=self.request.user.username)
        audit(
            None,
            AuditLog.EventType.IDENTITY_UPDATED,
            request=self.request,
            actor=self.request.user.username,
        )


def _iso(dt):
    return dt.isoformat() if dt else None


def _maintenance_public(m: MaintenanceMode) -> dict:
    """What the player site needs. The message and times are only shared once
    maintenance is switched on, so drafts stay private."""
    now = timezone.now()
    state = m.state(now)
    if state not in ('active', 'scheduled'):
        return {'active': False, 'scheduled': False, 'server_time': _iso(now)}
    return {
        'active': state == 'active', 'scheduled': state == 'scheduled',
        'message': m.message, 'starts_at': _iso(m.starts_at), 'ends_at': _iso(m.ends_at),
        'server_time': _iso(now),
    }


def _maintenance_admin(m: MaintenanceMode) -> dict:
    return {
        'enabled': m.enabled, 'state': m.state(), 'message': m.message,
        'starts_at': _iso(m.starts_at), 'ends_at': _iso(m.ends_at),
        'updated_at': _iso(m.updated_at), 'updated_by_username': m.updated_by_username,
    }


class MaintenanceStatusView(APIView):
    """GET /api/maintenance/ — public: is the player site under maintenance?"""
    permission_classes = [AllowAny]

    def get(self, request):
        res = Response(_maintenance_public(MaintenanceMode.load()))
        res['Cache-Control'] = 'no-store'
        return res


class AdminMaintenanceView(APIView):
    """GET/PUT /api/admin/maintenance/ — staff switch maintenance mode on or off
    and set its start and end times."""
    permission_classes = [IsAdminUser]

    def get(self, request):
        return Response(_maintenance_admin(MaintenanceMode.load()))

    def put(self, request):
        m = MaintenanceMode.load()
        d = request.data
        if 'enabled' in d:
            m.enabled = d['enabled'] in (True, 'true', 'True', '1', 1)
        if 'message' in d:
            m.message = str(d['message'] or '').strip()[:600]
        for field in ('starts_at', 'ends_at'):
            if field not in d:
                continue
            raw = d[field]
            if raw in (None, ''):
                setattr(m, field, None)
                continue
            value = parse_datetime(str(raw))
            if value is None:
                return Response({'detail': f'{field.replace("_", " ").capitalize()} is not a valid date and time.'},
                                status=status.HTTP_400_BAD_REQUEST)
            if timezone.is_naive(value):
                value = timezone.make_aware(value)
            setattr(m, field, value)
        if m.starts_at and m.ends_at and m.ends_at <= m.starts_at:
            return Response({'detail': 'The end time must be after the start time.'}, status=status.HTTP_400_BAD_REQUEST)
        if m.enabled and m.ends_at and m.ends_at <= timezone.now() and 'ends_at' in d:
            return Response({'detail': 'The end time is in the past. Choose a later time, or leave it empty.'},
                            status=status.HTTP_400_BAD_REQUEST)
        m.updated_by_username = request.user.get_username()[:150]
        m.save()
        audit(None, 'site_maintenance', request=request, actor=request.user.username, enabled=m.enabled,
              starts_at=_iso(m.starts_at), ends_at=_iso(m.ends_at))
        return Response(_maintenance_admin(m))
