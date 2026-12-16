"""notifications transport — read/mark endpoints."""
from __future__ import annotations

from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts import services as account_services

from . import services
from .models import Notification
from .serializers import NotificationSerializer


def _player_id(request) -> int | None:
    player = account_services.get_current_player(request)
    return player.id if player else None


class NotificationListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        player_id = _player_id(request)
        if player_id is None:
            return Response({'detail': 'player not found'}, status=status.HTTP_404_NOT_FOUND)
        qs = (
            Notification.objects
            .filter(player_id=player_id)
            .order_by('read', '-created_at')[:50]
        )
        return Response(NotificationSerializer(qs, many=True).data)


class NotificationReadView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, pk: int):
        player_id = _player_id(request)
        if player_id is None:
            return Response({'detail': 'player not found'}, status=status.HTTP_404_NOT_FOUND)
        found = services.mark_read(player_id, pk)
        if not found:
            return Response({'detail': 'not found'}, status=status.HTTP_404_NOT_FOUND)
        return Response({'detail': 'marked read'})


class NotificationReadAllView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        player_id = _player_id(request)
        if player_id is None:
            return Response({'detail': 'player not found'}, status=status.HTTP_404_NOT_FOUND)
        count = services.mark_all_read(player_id)
        return Response({'detail': f'{count} notifications marked read'})


# -- web push --------------------------------------------------------------------------------------

from rest_framework.permissions import AllowAny, IsAdminUser  # noqa: E402


class PushKeyView(APIView):
    """GET /api/notifications/push/key/ — the public key browsers subscribe with."""
    permission_classes = [AllowAny]

    def get(self, request):
        from . import push
        return Response({'public_key': push.keys().public_key})


class PushSubscribeView(APIView):
    """POST /api/notifications/push/subscribe/ {subscription} — turn notifications on
    for this phone; DELETE with {endpoint} turns them off. Works logged out too
    (staff messages); logged in, the player's own notifications come as well."""
    permission_classes = [AllowAny]

    def post(self, request):
        from . import push
        player_id = _player_id(request) if request.user and request.user.is_authenticated else None
        try:
            push.subscribe(player_id=player_id, data=request.data.get('subscription') or {},
                           user_agent=request.META.get('HTTP_USER_AGENT', ''))
        except ValueError as exc:
            return Response({'detail': str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response({'ok': True}, status=status.HTTP_201_CREATED)

    def delete(self, request):
        from . import push
        push.unsubscribe(str(request.data.get('endpoint') or ''))
        return Response(status=status.HTTP_204_NO_CONTENT)


class AdminPushView(APIView):
    """GET /api/admin/notifications/push/ — phones with notifications on and past
    messages; POST {title, body, url} sends a message to all of them."""
    permission_classes = [IsAdminUser]

    def get(self, request):
        from .models import PushBroadcast, PushSubscription
        return Response({
            'subscribers': PushSubscription.objects.count(),
            'players': PushSubscription.objects.exclude(player_id=None).values('player_id').distinct().count(),
            'history': [
                {'id': b.id, 'title': b.title, 'body': b.body, 'url': b.url, 'sent_by': b.sent_by,
                 'recipients': b.recipients, 'delivered': b.delivered, 'created_at': b.created_at.isoformat()}
                for b in PushBroadcast.objects.all()[:30]
            ],
        })

    def post(self, request):
        title = str(request.data.get('title') or '').strip()[:80]
        body = str(request.data.get('body') or '').strip()[:240]
        url = str(request.data.get('url') or '/').strip()[:300]
        if not title or not body:
            return Response({'detail': 'Write a title and a message.'}, status=status.HTTP_400_BAD_REQUEST)
        if not url.startswith('/'):
            return Response({'detail': 'The link must be a page on this site, starting with /.'}, status=status.HTTP_400_BAD_REQUEST)
        from .tasks import push_broadcast
        try:
            push_broadcast.delay(title, body, url, request.user.username)
        except Exception:  # noqa: BLE001 — no task queue (local runs): send now
            push_broadcast(title, body, url, request.user.username)
        account_services.audit(None, 'push_broadcast', None, title=title, by=request.user.username)
        return Response({'ok': True}, status=status.HTTP_202_ACCEPTED)
