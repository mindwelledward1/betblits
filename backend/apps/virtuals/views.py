from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAdminUser, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts import services as accounts_services
from apps.wallet.services import get_balance_dto

from . import services
from .models import VirtualLeague, VirtualLeg, VirtualMatch, VirtualSettings, VirtualTeam, VirtualTicket


def _player(request):
    return accounts_services.get_current_player(request) if request.user and request.user.is_authenticated else None


class OverviewView(APIView):
    """GET /api/virtual/ — settings players see and the five leagues."""
    permission_classes = [AllowAny]

    def get(self, request):
        cfg = VirtualSettings.load()
        return Response({
            'server_time': timezone.now().isoformat(),
            'enabled': cfg.enabled, 'half_seconds': cfg.half_seconds, 'halftime_seconds': cfg.halftime_seconds,
            'min_stake': str(cfg.min_stake), 'max_stake': str(cfg.max_stake),
            'max_selections': cfg.max_selections, 'max_payout': str(cfg.max_payout),
            'leagues': [services.league_payload(lg) for lg in VirtualLeague.objects.all()],
        })


class BoardView(APIView):
    """GET /api/virtual/leagues/<code>/ — live, upcoming, results and the table."""
    permission_classes = [AllowAny]

    def get(self, request, code: str):
        league = get_object_or_404(VirtualLeague, code=code)
        return Response(services.board(league))


class TicketView(APIView):
    """POST /api/virtual/tickets/ {stake, legs: [{match, pick, odds}]}."""
    permission_classes = [IsAuthenticated]

    def post(self, request):
        player = _player(request)
        if player is None:
            return Response({'detail': 'Player not found.'}, status=status.HTTP_404_NOT_FOUND)
        legs = request.data.get('legs')
        if not isinstance(legs, list):
            return Response({'detail': 'Pick at least one result.'}, status=status.HTTP_400_BAD_REQUEST)
        from apps.wallet.services import InsufficientFunds
        try:
            ticket = services.place_ticket(player=player, stake=request.data.get('stake'), legs=legs)
        except services.OddsChanged as exc:
            return Response({'detail': str(exc), 'code': 'odds_changed'}, status=status.HTTP_409_CONFLICT)
        except services.VirtualError as exc:
            return Response({'detail': str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        except InsufficientFunds:
            return Response({'detail': 'Not enough money in your wallet.'}, status=status.HTTP_402_PAYMENT_REQUIRED)
        return Response({'ticket': services.ticket_payload(ticket), 'balance': str(get_balance_dto(player.id).balance)},
                        status=status.HTTP_201_CREATED)


class MyTicketsView(APIView):
    """GET /api/virtual/my-tickets/?status=pending|settled — the player's last 50 tickets."""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        player = _player(request)
        if player is None:
            return Response({'results': []})
        qs = VirtualTicket.objects.filter(player=player)
        which = request.query_params.get('status')
        if which == 'pending':
            qs = qs.filter(status='pending')
        elif which == 'settled':
            qs = qs.exclude(status='pending')
        now = timezone.now()
        return Response({'results': [services.ticket_payload(t, now) for t in qs[:50]]})


# -- staff ----------------------------------------------------------------------------------------

def _num(value, cast, lo, hi):
    v = cast(value)
    if v < lo or v > hi:
        raise ValueError
    return v


class AdminSettingsView(APIView):
    """GET/PATCH /api/admin/virtual/settings/."""
    permission_classes = [IsAdminUser]

    FIELDS = {
        'half_seconds': (int, 20, 1800), 'halftime_seconds': (int, 0, 600), 'betting_seconds': (int, 15, 3600),
        'rounds_ahead': (int, 1, 10), 'max_selections': (int, 1, 30),
        'margin_percent': (lambda v: services.Decimal(str(v)), 0, 30),
        'min_stake': (lambda v: services.Decimal(str(v)), services.Decimal('0.01'), 100000),
        'max_stake': (lambda v: services.Decimal(str(v)), services.Decimal('0.01'), 1000000),
        'max_payout': (lambda v: services.Decimal(str(v)), 1, 10000000),
        'goals_per_match': (lambda v: services.Decimal(str(v)), services.Decimal('0.5'), 8),
    }

    def get(self, request):
        return Response(services.settings_payload(VirtualSettings.load()))

    def patch(self, request):
        cfg = VirtualSettings.load()
        timing = False
        for key, (cast, lo, hi) in self.FIELDS.items():
            if key in request.data:
                try:
                    value = _num(request.data[key], cast, lo, hi)
                except (ValueError, TypeError, ArithmeticError):
                    return Response({'detail': f'{key.replace("_", " ").capitalize()} must be between {lo} and {hi}.'},
                                    status=status.HTTP_400_BAD_REQUEST)
                if key in ('half_seconds', 'halftime_seconds', 'betting_seconds') and getattr(cfg, key) != value:
                    timing = True
                setattr(cfg, key, value)
        if 'enabled' in request.data:
            cfg.enabled = bool(request.data['enabled'])
        if cfg.min_stake > cfg.max_stake:
            return Response({'detail': 'The minimum stake can’t be above the maximum.'}, status=status.HTTP_400_BAD_REQUEST)
        cfg.save()
        if timing:
            # Rounds not yet started follow the new timings (live matches finish as planned).
            now = timezone.now()
            for league in VirtualLeague.objects.all():
                live_end = (VirtualMatch.objects.filter(league=league, status=VirtualMatch.Status.LIVE)
                            .order_by('-ends_at').values_list('ends_at', flat=True).first())
                services.reschedule(league, cfg, max(now, live_end or now) + services.timedelta(seconds=cfg.betting_seconds))
        accounts_services.audit(None, 'virtual_settings_changed', None, by=request.user.username)
        return Response(services.settings_payload(cfg))


class AdminLeaguesView(APIView):
    """GET /api/admin/virtual/leagues/; POST .../<code>/pause|resume/."""
    permission_classes = [IsAdminUser]
    action = None

    def get(self, request):
        out = []
        for league in VirtualLeague.objects.all():
            row = services.league_payload(league)
            row['next_kickoff'] = (VirtualMatch.objects.filter(league=league, status=VirtualMatch.Status.SCHEDULED)
                                   .order_by('kickoff_at').values_list('kickoff_at', flat=True).first())
            row['live'] = VirtualMatch.objects.filter(league=league, status=VirtualMatch.Status.LIVE).count()
            out.append(row)
        return Response({'results': out})

    def post(self, request, code: str):
        league = get_object_or_404(VirtualLeague, code=code)
        league = services.pause(league) if self.action == 'pause' else services.resume(league)
        accounts_services.audit(None, f'virtual_league_{self.action}d', None, league=league.code, by=request.user.username)
        return Response(services.league_payload(league))


class AdminTeamsView(APIView):
    """GET /api/admin/virtual/teams/?league=<code>; PATCH .../<id>/ {name, short_name, rating, color, color2}."""
    permission_classes = [IsAdminUser]

    def get(self, request):
        qs = VirtualTeam.objects.select_related('league')
        if request.query_params.get('league'):
            qs = qs.filter(league__code=request.query_params['league'])
        return Response({'results': [
            {**services.team_payload(t), 'short_name': t.short_name, 'rating': t.rating, 'league': t.league.code}
            for t in qs.order_by('league__sort_order', '-rating', 'name')]})

    def patch(self, request, pk: int):
        team = get_object_or_404(VirtualTeam, pk=pk)
        data = request.data
        if 'name' in data:
            name = str(data['name']).strip()[:60]
            if not name:
                return Response({'detail': 'Enter a name.'}, status=status.HTTP_400_BAD_REQUEST)
            team.name = name
        if 'short_name' in data:
            short = str(data['short_name']).strip().upper()[:4]
            if not short:
                return Response({'detail': 'Enter a short name.'}, status=status.HTTP_400_BAD_REQUEST)
            team.short_name = short
        if 'rating' in data:
            try:
                team.rating = _num(data['rating'], int, 1, 100)
            except (ValueError, TypeError):
                return Response({'detail': 'Rating must be between 1 and 100.'}, status=status.HTTP_400_BAD_REQUEST)
        import re
        for key in ('color', 'color2'):
            if key in data:
                if not re.fullmatch(r'#[0-9A-Fa-f]{6}', str(data[key])):
                    return Response({'detail': 'Colours must look like #1D4ED8.'}, status=status.HTTP_400_BAD_REQUEST)
                setattr(team, key, str(data[key]).upper())
        team.save()
        return Response({**services.team_payload(team), 'short_name': team.short_name, 'rating': team.rating,
                         'league': team.league.code})


class AdminMatchesView(APIView):
    """GET /api/admin/virtual/matches/?league=&status=; POST .../<id>/void/."""
    permission_classes = [IsAdminUser]

    def get(self, request):
        qs = VirtualMatch.objects.select_related('home', 'away', 'league')
        if request.query_params.get('league'):
            qs = qs.filter(league__code=request.query_params['league'])
        which = request.query_params.get('status')
        if which in VirtualMatch.Status.values:
            qs = qs.filter(status=which)
        qs = qs.order_by('-kickoff_at', 'id') if which != 'scheduled' else qs.order_by('kickoff_at', 'id')
        cfg, now = VirtualSettings.load(), timezone.now()
        from django.db.models import Count, Sum
        rows = list(qs[:100])
        totals = {r['match']: r for r in VirtualLeg.objects.filter(match__in=rows)
                  .values('match').annotate(picks=Count('id'), stakes=Sum('ticket__stake'))}
        out = []
        for m in rows:
            row = services.match_payload(m, cfg, now)
            if m.status == VirtualMatch.Status.LIVE:   # staff see the final score already drawn
                row['final_score'] = [m.home_goals, m.away_goals]
            row['league_name'] = m.league.name
            row['picks'] = totals.get(m.id, {}).get('picks', 0)
            row['stakes'] = str(totals.get(m.id, {}).get('stakes') or 0)
            out.append(row)
        return Response({'results': out})

    def post(self, request, pk: int):
        try:
            settled = services.void_match(pk)
        except VirtualMatch.DoesNotExist:
            return Response({'detail': 'Not found.'}, status=status.HTTP_404_NOT_FOUND)
        except services.VirtualError as exc:
            return Response({'detail': str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        accounts_services.audit(None, 'virtual_match_voided', None, match=pk, by=request.user.username)
        return Response({'settled': settled})


class AdminStatsView(APIView):
    """GET /api/admin/virtual/stats/?days=7 and the latest tickets."""
    permission_classes = [IsAdminUser]

    def get(self, request):
        try:
            days = max(1, min(int(request.query_params.get('days', 7)), 90))
        except ValueError:
            days = 7
        latest = VirtualTicket.objects.select_related('player')[:30]
        return Response({**services.stats(days), 'latest': [
            {**services.ticket_payload(t), 'player': t.player.username}
            for t in latest]})
