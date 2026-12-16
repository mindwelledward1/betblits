"""sportsbook transport — views move data; placement logic lives in services."""
from __future__ import annotations

import logging

from django.db.models import Count, IntegerField, OuterRef, Prefetch, Q, Subquery
from django.db.models.functions import Coalesce
from rest_framework import mixins, status, viewsets
from rest_framework.pagination import PageNumberPagination
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny, IsAdminUser, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts import services as accounts_services
from apps.wallet.services import InsufficientFunds

from . import booking as booking_services
from . import cashout as cashout_services
from . import services
from .dtos import AccumulatorRequestDTO, BetRequestDTO
from .models import Bet, BetLeg, BetSlip, Event, Market
from .serializers import BetSerializer, BetSlipSerializer, EventDetailSerializer, EventSerializer, quick_markets_for

logger = logging.getLogger(__name__)


class EventPagination(PageNumberPagination):
    """25 per page by default; listings can ask for a full board with ?page_size=."""
    page_size = 25
    page_size_query_param = 'page_size'
    max_page_size = 500


class EventViewSet(viewsets.ModelViewSet):
    serializer_class = EventSerializer
    pagination_class = EventPagination
    # Events are publicly browsable; mutations require auth.
    permission_classes = [AllowAny]

    def get_queryset(self):
        params = self.request.query_params
        featured = params.get('featured') == 'true'
        upcoming = params.get('upcoming') == 'true'
        priced = {'true': True, 'false': False}.get(params.get('priced', ''))
        qs = services.list_events(
            featured=featured or None, sport=params.get('sport'), upcoming=upcoming, priced=priced,
        )
        # `id` last so equal kick-off/name rows page deterministically (no repeats/gaps).
        ordering = qs.query.order_by or [*Event._meta.ordering, 'id']
        # Open markets per match as a subquery: a JOIN + GROUP BY over every market made
        # the full list (and its page count) take seconds.
        open_markets = (Market.objects.filter(event=OuterRef('pk'), is_open=True).order_by()
                        .values('event').annotate(n=Count('id')).values('n'))
        qs = qs.select_related('home_team', 'away_team', 'league').annotate(
            markets_count=Coalesce(Subquery(open_markets, output_field=IntegerField()), 0),
        ).order_by(*ordering)
        if self.action == 'retrieve':
            qs = qs.prefetch_related(Prefetch(
                'markets', queryset=services.offered_markets(Market.objects.all()).prefetch_related('outcomes'),
            ))
        return qs

    def list(self, request, *args, **kwargs):
        queryset = self.filter_queryset(self.get_queryset())
        page = self.paginate_queryset(queryset)
        rows = page if page is not None else list(queryset)
        # The market chips' prices (O/U, DC, GG/NG) for just this page, in two flat queries.
        context = {**self.get_serializer_context(), 'quick_markets': quick_markets_for(e.pk for e in rows)}
        data = self.get_serializer_class()(rows, many=True, context=context).data
        return self.get_paginated_response(data) if page is not None else Response(data)

    def get_serializer_class(self):
        return EventDetailSerializer if self.action == 'retrieve' else EventSerializer

    @action(detail=False, methods=['get'], url_path='sport-counts')
    def sport_counts(self, request):
        """Bettable matches per sport, for the site menu: one cached query instead of a
        request per sport (which ran into the rate limit for players on shared mobile IPs)."""
        from django.core.cache import cache
        counts = cache.get('sportsbook:sport-counts')
        if counts is None:
            rows = (services.list_events(upcoming=True, priced=True)
                    .order_by().values('sport').annotate(n=Count('id')))
            counts = {r['sport']: r['n'] for r in rows}
            cache.set('sportsbook:sport-counts', counts, 60)
        return Response(counts)

    def get_permissions(self):
        if self.action in (
            'create', 'update', 'partial_update', 'destroy', 'settle', 'settle_score', 'settle_market',
        ):
            return [IsAdminUser()]
        return [AllowAny()]

    @action(detail=False, methods=['get'], url_path='prices')
    def prices(self, request):
        """Current prices for a bet slip: ?events=1,2&outcomes=5,6 (max 50 each)."""
        def ids(name):
            raw = request.query_params.get(name, '')
            return [int(v) for v in raw.split(',') if v.strip().isdigit()][:50]
        return Response(services.current_prices(event_ids=ids('events'), outcome_ids=ids('outcomes')))

    @action(detail=True, methods=['get'], url_path='combos')
    def combos(self, request, pk=None):
        """Ready-made combined picks for this match (two picks priced together), for the Combined tab."""
        from . import combos
        data = combos.for_event(int(pk))
        if data is None:
            return Response({'detail': 'Event not found'}, status=status.HTTP_404_NOT_FOUND)
        return Response(data)

    @action(detail=True, methods=['post'], url_path='settle-score')
    def settle_score(self, request, pk=None):
        """Record the final (90-minute) score and settle the 1X2 plus every market
        those facts decide. Takes {home, away, ht_home?, ht_away?} and optional
        corners_home/away, yellow_home/away, red_home/away for stats markets."""
        try:
            home, away = int(request.data['home']), int(request.data['away'])
            ht_home = request.data.get('ht_home')
            ht_away = request.data.get('ht_away')
            ht_home = int(ht_home) if ht_home not in (None, '') else None
            ht_away = int(ht_away) if ht_away not in (None, '') else None
            if min(home, away) < 0 or (ht_home is not None and ht_home < 0) or (ht_away is not None and ht_away < 0):
                raise ValueError('scores must be non-negative')
            if (ht_home is None) != (ht_away is None):
                raise ValueError('give both half-time scores or neither')
            def pair(prefix):
                h, a = request.data.get(f'{prefix}_home'), request.data.get(f'{prefix}_away')
                if h in (None, '') and a in (None, ''):
                    return None
                if h in (None, '') or a in (None, '') or int(h) < 0 or int(a) < 0:
                    raise ValueError(f'give both {prefix} counts (non-negative) or neither')
                return int(h), int(a)
            count = services.settle_event_from_score(
                int(pk), home=home, away=away, ht_home=ht_home, ht_away=ht_away,
                corners=pair('corners'), yellow=pair('yellow'), red=pair('red'),
            )
        except (KeyError, TypeError, ValueError) as exc:
            return Response({'detail': str(exc) or 'home and away are required'}, status=status.HTTP_400_BAD_REQUEST)
        except Event.DoesNotExist:
            return Response({'detail': 'Event not found'}, status=status.HTTP_404_NOT_FOUND)
        from apps.accounts.services import audit
        audit(None, 'event_settled_score', request, event_id=int(pk), home=home, away=away, bets_settled=count)
        return Response({'event': int(pk), 'score': f'{home}-{away}', 'bets_settled': count})

    @action(detail=True, methods=['post'], url_path=r'markets/(?P<market_id>[0-9]+)/settle')
    def settle_market(self, request, pk=None, market_id=None):
        """Operator settlement of one market: {winners: [outcome_id, ...]} or {void: true}."""
        if not Market.objects.filter(pk=market_id, event_id=pk).exists():
            return Response({'detail': 'Market not found'}, status=status.HTTP_404_NOT_FOUND)
        try:
            winners = [int(w) for w in (request.data.get('winners') or [])]
            count = services.settle_market_manually(
                int(market_id), winners=winners, void=bool(request.data.get('void')),
            )
        except (TypeError, ValueError) as exc:
            return Response({'detail': str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        from apps.accounts.services import audit
        audit(None, 'market_settled', request, event_id=int(pk), market_id=int(market_id), bets_settled=count)
        return Response({'market': int(market_id), 'bets_settled': count})

    @action(detail=True, methods=['post'], url_path='settle')
    def settle(self, request, pk=None):
        """Settle every open bet on this event from one result.
        Takes {result: 'home'|'draw'|'away'|'void'}."""
        result = request.data.get('result', '')
        try:
            count = services.settle_event(int(pk), result)
        except ValueError as exc:
            return Response({'detail': str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        from apps.accounts.services import audit
        audit(None, 'event_settled', request, event_id=int(pk), result=result, bets_settled=count)
        return Response({'event': int(pk), 'result': result, 'bets_settled': count})


def _cash_out_response(request, kind: str, pk):
    """POST …/<id>/cashout/ {expected, amount?} — take the cash-out offer."""
    from decimal import Decimal, InvalidOperation
    player = accounts_services.get_current_player(request)
    if player is None:
        return Response({'detail': 'Player not found.'}, status=status.HTTP_404_NOT_FOUND)
    try:
        expected = Decimal(str(request.data.get('expected')))
        raw_amount = request.data.get('amount')
        amount = Decimal(str(raw_amount)) if raw_amount not in (None, '') else None
        if expected <= 0 or (amount is not None and amount <= 0):
            raise InvalidOperation
    except (InvalidOperation, ValueError, TypeError):
        return Response({'detail': 'Send the cash-out value you accepted.'}, status=status.HTTP_400_BAD_REQUEST)
    try:
        ticket, record = cashout_services.cash_out(
            kind=kind, ticket_id=int(pk), player_id=player.id, expected=expected, amount=amount,
        )
    except cashout_services.CashoutChanged as exc:
        return Response({'detail': str(exc), 'code': 'cashout_changed', 'value': str(exc.value)},
                        status=status.HTTP_409_CONFLICT)
    except cashout_services.CashoutUnavailable as exc:
        return Response({'detail': str(exc), 'code': 'cashout_unavailable'}, status=status.HTTP_409_CONFLICT)
    serializer = BetSerializer if kind == 'bet' else BetSlipSerializer
    from apps.wallet import services as wallet_services
    return Response({
        'paid': str(record.amount), 'full': record.full,
        'balance': str(wallet_services.get_balance_dto(player.id).balance),
        'ticket': serializer(ticket, context={'request': request}).data,
    })


class BetViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.CreateModelMixin, viewsets.GenericViewSet):
    serializer_class = BetSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        player = accounts_services.get_current_player(self.request)
        if player is None:
            return Bet.objects.none()
        return (
            Bet.objects.filter(player_id=player.id)
            .select_related('outcome_ref__market', 'event_ref__home_team', 'event_ref__away_team', 'event_ref__league').order_by('-placed_at')
        )

    def create(self, request, *args, **kwargs):
        player = accounts_services.get_current_player(request)
        if player:
            try:
                accounts_services.check_responsible_gambling(player)
            except ValueError as exc:
                return Response({'detail': str(exc)}, status=status.HTTP_403_FORBIDDEN)
        try:
            dto = BetRequestDTO(
                player_id=player.id if player else None,
                event=request.data.get('event'),
                event_id=request.data.get('event_id'),
                selection=request.data.get('selection') or 'home',
                outcome_id=request.data.get('outcome_id'),
                stake=request.data.get('stake'),
                odds=request.data.get('odds'),
            )
            policy = str(request.data.get('accept_odds') or 'ask')
            odds = dto.odds
            for _ in range(3):           # the player's odds-change choice: re-strike at the current price
                try:
                    bet = services.place_bet(
                        event=dto.event, stake=dto.stake, odds=odds, player_id=dto.player_id,
                        event_id=dto.event_id, selection=dto.selection, outcome_id=dto.outcome_id,
                        wallet=request.data.get('wallet'), free_bet_id=request.data.get('free_bet_id'),
                    )
                    break
                except services.OddsChanged as moved:
                    if not services.odds_change_acceptable(policy, moved):
                        raise
                    odds = moved.current
            else:
                raise services.SelectionUnavailable('The price keeps moving: try again in a moment.')
        except services.OddsChanged as exc:
            return Response(
                {
                    'detail': str(exc), 'code': 'odds_changed', 'odds': str(exc.current),
                    'outcome_id': exc.outcome_id, 'event_id': exc.event_id, 'selection': exc.selection,
                },
                status=status.HTTP_409_CONFLICT,
            )
        except services.SelectionUnavailable as exc:
            return Response({'detail': str(exc), 'code': 'suspended'}, status=status.HTTP_409_CONFLICT)
        except InsufficientFunds as exc:
            return Response({'detail': str(exc)}, status=status.HTTP_402_PAYMENT_REQUIRED)
        except (ValueError, Exception) as exc:  # noqa: BLE001
            return Response({'detail': str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(self.get_serializer(bet).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=['post'])
    def cashout(self, request, pk=None):
        return _cash_out_response(request, 'bet', pk)


class BetSlipViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.CreateModelMixin, viewsets.GenericViewSet):
    """Accumulator slips for the authenticated player."""
    serializer_class = BetSlipSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        player = accounts_services.get_current_player(self.request)
        if player is None:
            return BetSlip.objects.none()
        return BetSlip.objects.filter(player_id=player.id).prefetch_related(
            Prefetch('legs', queryset=BetLeg.objects.select_related('outcome_ref__market', 'event_ref__home_team', 'event_ref__away_team', 'event_ref__league')),
        ).order_by('-placed_at')

    def create(self, request, *args, **kwargs):
        player = accounts_services.get_current_player(request)
        if player:
            try:
                accounts_services.check_responsible_gambling(player)
            except ValueError as exc:
                return Response({'detail': str(exc)}, status=status.HTTP_403_FORBIDDEN)
        try:
            dto = AccumulatorRequestDTO(
                player_id=player.id if player else None,
                stake=request.data.get('stake'),
                legs=request.data.get('legs') or [],
            )
            policy = str(request.data.get('accept_odds') or 'ask')
            legs = [leg.model_dump() for leg in dto.legs]
            for _ in range(len(legs) * 2 + 1):   # the player's odds-change choice, leg by leg
                try:
                    slip = services.place_accumulator(stake=dto.stake, legs=legs, player_id=dto.player_id,
                                                      wallet=request.data.get('wallet'),
                                                      free_bet_id=request.data.get('free_bet_id'))
                    break
                except services.OddsChanged as moved:
                    if not services.odds_change_acceptable(policy, moved):
                        raise
                    for leg in legs:
                        if ((moved.outcome_id is not None and leg.get('outcome_id') == moved.outcome_id)
                                or (moved.outcome_id is None and leg.get('event_id') == moved.event_id
                                    and (leg.get('selection') or 'home') == moved.selection)):
                            leg['odds'] = moved.current
            else:
                raise services.SelectionUnavailable('Prices keep moving: try again in a moment.')
        except services.OddsChanged as exc:
            return Response(
                {
                    'detail': str(exc), 'code': 'odds_changed', 'odds': str(exc.current),
                    'outcome_id': exc.outcome_id, 'event_id': exc.event_id, 'selection': exc.selection,
                },
                status=status.HTTP_409_CONFLICT,
            )
        except services.SelectionUnavailable as exc:
            return Response({'detail': str(exc), 'code': 'suspended'}, status=status.HTTP_409_CONFLICT)
        except InsufficientFunds as exc:
            return Response({'detail': str(exc)}, status=status.HTTP_402_PAYMENT_REQUIRED)
        except (ValueError, Exception) as exc:  # noqa: BLE001
            return Response({'detail': str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(self.get_serializer(slip).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=['post'])
    def cashout(self, request, pk=None):
        return _cash_out_response(request, 'slip', pk)


class AdminBetViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    """Staff-only view of all bets across all players."""
    serializer_class = BetSerializer
    permission_classes = [IsAdminUser]

    def get_queryset(self):
        qs = Bet.objects.order_by('-placed_at')
        status_filter = self.request.query_params.get('status')
        if status_filter:
            qs = qs.filter(status=status_filter)
        return qs[:200]

    @action(detail=True, methods=['post'], url_path='settle')
    def settle(self, request, pk=None):
        """Settle a bet. Takes {outcome: 'won'|'lost'|'void'}."""
        outcome = request.data.get('outcome', '')
        if outcome not in ('won', 'lost', 'void'):
            return Response(
                {'detail': "outcome must be 'won', 'lost', or 'void'"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            bet = services.settle_bet(int(pk), outcome)
        except Bet.DoesNotExist:
            return Response({'detail': 'Bet not found'}, status=status.HTTP_404_NOT_FOUND)
        except Exception as exc:  # noqa: BLE001
            return Response({'detail': str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        # Audit
        from apps.accounts.services import audit
        audit(bet.player_id, 'bet_settled', request, bet_id=bet.id, outcome=outcome)
        return Response(self.get_serializer(bet).data)


class BookingCodeCreateView(APIView):
    """POST /api/booking-codes/ {selections: [{event_id, selection} | {outcome_id}]}
    -> a short code anyone can load. Guests may book codes too."""
    permission_classes = [AllowAny]

    def post(self, request):
        player = accounts_services.get_current_player(request)
        try:
            booking = booking_services.create_booking(
                request.data.get('selections'), player_id=player.id if player else None,
            )
        except ValueError as exc:
            return Response({'detail': str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(booking_services.booking_payload(booking), status=status.HTTP_201_CREATED)


class BookingCodeDetailView(APIView):
    """GET /api/booking-codes/<code>/ -> the picks with current prices."""
    permission_classes = [AllowAny]

    def get(self, request, code: str):
        payload = booking_services.load_booking(code)
        if payload is None:
            return Response({'detail': 'Booking code not found.'}, status=status.HTTP_404_NOT_FOUND)
        return Response(payload)


class MultiBetBonusView(APIView):
    """GET /api/multibet-bonus/ -> the accumulator bonus ladder."""
    permission_classes = [AllowAny]

    def get(self, request):
        return Response(services.multibet_bonus_info())


class BetSlipCheckView(APIView):
    """POST /api/betslips/check/ {legs: [...]} — for the bet slip: can these
    picks share a multiple (same-match rules), and at what combined price?"""
    permission_classes = [AllowAny]

    def post(self, request):
        legs = request.data.get('legs')
        if not isinstance(legs, list) or not legs or len(legs) > 50:
            return Response({'detail': 'legs must be a list of 1-50 picks'}, status=400)
        return Response(services.check_accumulator([leg for leg in legs if isinstance(leg, dict)]))


class CashoutOffersView(APIView):
    """GET /api/cashout/offers/?bets=1,2&slips=3 — current cash-out offers on
    the player's open tickets, polled while a ticket is on screen."""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        from .models import CashoutSettings
        player = accounts_services.get_current_player(request)
        if player is None:
            return Response({'bets': {}, 'slips': {}})

        def ids(name):
            return [int(v) for v in request.query_params.get(name, '').split(',') if v.strip().isdigit()][:50]

        cfg = CashoutSettings.load()
        bets = Bet.objects.filter(player_id=player.id, pk__in=ids('bets')).select_related(
            'event_ref', 'outcome_ref__market__event')
        slips = BetSlip.objects.filter(player_id=player.id, pk__in=ids('slips')).prefetch_related(
            Prefetch('legs', queryset=BetLeg.objects.select_related('event_ref', 'outcome_ref__market__event')))
        return Response({
            'bets': {b.id: cashout_services.bet_offer(b, cfg).as_dict() for b in bets},
            'slips': {sl.id: cashout_services.slip_offer(sl, cfg).as_dict() for sl in slips},
        })


class AdminCashoutSettingsView(APIView):
    """GET/PUT /api/admin/sportsbook/cashout/ — cash-out switches and margin, the house
    protection rules, plus what has been cashed out (today, all time, the latest)."""
    permission_classes = [IsAdminUser]
    BOOLS = ('block_flagged_players', 'allow_singles', 'allow_multiples')
    INTS = ('max_percent_of_win', 'min_seconds_after_bet', 'live_until_minute', 'live_delay_seconds')

    def _payload(self):
        from django.db.models import Sum
        from django.utils import timezone
        from .models import Cashout, CashoutSettings
        cfg = CashoutSettings.load()
        today = timezone.localdate()
        agg = lambda qs: qs.aggregate(n=Count('id'), total=Sum('amount'))  # noqa: E731
        t, a = agg(Cashout.objects.filter(created_at__date=today)), agg(Cashout.objects.all())
        recent = Cashout.objects.select_related('bet', 'slip').order_by('-created_at')[:30]
        return {
            'enabled': cfg.enabled, 'allow_partial': cfg.allow_partial, 'in_play': cfg.in_play,
            'margin_percent': f'{cfg.margin_percent:.2f}', 'min_amount': f'{cfg.min_amount:.2f}',
            **{f: getattr(cfg, f) for f in self.BOOLS}, **{f: getattr(cfg, f) for f in self.INTS},
            'live_margin_percent': f'{cfg.live_margin_percent:.2f}', 'max_amount': f'{cfg.max_amount:.2f}',
            'recent': [{
                'id': c.id, 'ticket': (c.bet.code if c.bet_id else c.slip.code) or (f'#{c.bet_id}' if c.bet_id else f'M{c.slip_id}'),
                'player_id': c.player_id, 'amount': str(c.amount), 'stake': str(c.stake_portion), 'full': c.full,
                'potential': str((c.bet.stake * c.bet.odds) if c.bet_id else (c.slip.stake * c.slip.combined_odds)),
                'created_at': c.created_at,
            } for c in recent],
            'updated_at': cfg.updated_at,
            'stats': {
                'today': {'count': t['n'], 'total': str(t['total'] or 0)},
                'all_time': {'count': a['n'], 'total': str(a['total'] or 0)},
            },
        }

    def get(self, request):
        return Response(self._payload())

    def put(self, request):
        from decimal import Decimal, InvalidOperation
        from .models import CashoutSettings
        cfg = CashoutSettings.load()
        data = request.data
        for flag in ('enabled', 'allow_partial', 'in_play', *self.BOOLS):
            if flag in data:
                setattr(cfg, flag, bool(data[flag]))
        try:
            for f in self.INTS:
                if f in data:
                    setattr(cfg, f, int(data[f]))
            if not 0 <= cfg.max_percent_of_win <= 100:
                raise ValueError('The most an offer can be: 0–100% of the possible win (0 = no cap).')
            if not 0 <= cfg.min_seconds_after_bet <= 3600:
                raise ValueError('Wait after placing: 0–3600 seconds.')
            if not 0 <= cfg.live_until_minute <= 120:
                raise ValueError('In-play cash-out cut-off: minute 0–120 (0 = all match).')
            if not 0 <= cfg.live_delay_seconds <= 10:
                raise ValueError('In-play cash-out delay: 0–10 seconds.')
            if 'live_margin_percent' in data:
                live_margin = Decimal(str(data['live_margin_percent']))
                if not Decimal('0') <= live_margin <= Decimal('50'):
                    raise ValueError('The in-play margin must be between 0% and 50%.')
                cfg.live_margin_percent = live_margin
            if 'max_amount' in data:
                cap = Decimal(str(data['max_amount'] or 0))
                if cap < 0:
                    raise ValueError('The most one cash-out pays can’t be negative (0 = no cap).')
                cfg.max_amount = cap
            if 'margin_percent' in data:
                margin = Decimal(str(data['margin_percent']))
                if not Decimal('0') <= margin <= Decimal('50'):
                    raise ValueError('The margin must be between 0% and 50%.')
                cfg.margin_percent = margin
            if 'min_amount' in data:
                minimum = Decimal(str(data['min_amount']))
                if minimum < Decimal('0.01'):
                    raise ValueError('The minimum must be at least $0.01.')
                cfg.min_amount = minimum
        except (InvalidOperation, TypeError):
            return Response({'detail': 'Enter numbers for the margins and amounts.'}, status=status.HTTP_400_BAD_REQUEST)
        except ValueError as exc:
            return Response({'detail': str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        cfg.save()
        accounts_services.audit(None, 'cashout_settings', request,
                                enabled=cfg.enabled, margin=str(cfg.margin_percent))
        return Response(self._payload())


class AdminUnlockMarketsView(APIView):
    """POST /api/admin/sportsbook/unlock-markets/ — reopen every market and
    betting option on every upcoming and live match (not past the lock minute),
    and clear holds. Returns what was reopened."""
    permission_classes = [IsAdminUser]

    def post(self, request):
        from apps.accounts import services as accounts_services
        from . import live_guard
        from .models import Event, LiveTradingSettings, Market, MarketOutcome
        from .unlock import unlock_markets
        report = unlock_markets(
            Event=Event, Market=Market, MarketOutcome=MarketOutcome,
            lock_minute=LiveTradingSettings.load().lock_minute, after_live=live_guard.close_decided,
        )
        accounts_services.audit(None, 'markets_unlocked', request, **report)
        return Response(report)


class LiveRulesView(APIView):
    """GET /api/live-rules/ — the live-betting and cash-out numbers in force, for
    the player's Betting rules page (it updates by itself when staff change them)."""
    permission_classes = [AllowAny]
    authentication_classes: list = []

    def get(self, request):
        from .models import CashoutSettings, LiveTradingSettings
        from .services import live_betting_enabled
        cfg, co = LiveTradingSettings.load(), CashoutSettings.load()
        late = dict(LATE_MARKET_CHOICES)
        return Response({
            'live_enabled': live_betting_enabled(), 'lock_minute': cfg.lock_minute,
            'late_markets': [late.get(k, k) for k in cfg.late_market_kinds or []], 'late_minute': cfg.late_minute,
            'accept_delay_seconds': cfg.accept_delay_seconds, 'price_age_seconds': cfg.live_price_grace_seconds,
            'goal_lock_seconds': cfg.betstop_seconds, 'red_card_lock_seconds': cfg.redcard_lock_seconds,
            'big_lead_goals': cfg.big_lead_goals, 'live_min_odds': f'{cfg.live_min_odds:.2f}',
            'cashout_enabled': co.enabled, 'cashout_in_play': co.in_play,
            'cashout_deduction': f'{co.live_margin_percent:.2f}',
            'cashout_prematch_deduction': f'{co.margin_percent:.2f}',
        })


# Kinds of market the operator may keep open after the closing minute.
LATE_MARKET_CHOICES = [
    ('match_result', 'Match result (1X2)'), ('double_chance', 'Double chance'), ('draw_no_bet', 'Draw no bet'),
    ('over_under', 'Total goals (over/under)'), ('home_over_under', 'Home team goals'),
    ('away_over_under', 'Away team goals'), ('btts', 'Both teams to score'), ('correct_score', 'Correct score'),
    ('exact_goals', 'Exact goals'), ('odd_even', 'Odd/even goals'), ('asian_handicap', 'Asian handicap'),
    ('handicap_result', 'Handicap (3-way)'),
]


class AdminLiveTradingSettingsView(APIView):
    """GET/PUT /api/admin/sportsbook/live-trading/ — every in-play rule (live_guard):
    live on/off, closing minute, late markets and their minute, safety delay, price
    age limit, goal and red-card lock seconds, big-lead goals and lowest odds. Also
    lists the matches staff have suspended."""
    permission_classes = [IsAdminUser]
    # field: (lowest, highest, message)
    INTS = {
        'lock_minute': (0, 120, 'Closing minute: 0–120 (0 = never).'),
        'late_minute': (1, 120, 'Late markets minute: 1–120.'),
        'accept_delay_seconds': (0, 30, 'Safety delay: 0–30 seconds.'),
        'live_price_grace_seconds': (15, 600, 'Price age limit: 15–600 seconds.'),
        'betstop_seconds': (0, 300, 'Goal lock: 0–300 seconds (0 = off).'),
        'redcard_lock_seconds': (0, 300, 'Red card lock: 0–300 seconds (0 = off).'),
        'big_lead_goals': (0, 10, 'Big lead: 0–10 goals (0 = off).'),
        'stale_live_minutes': (0, 240, 'Clear stale live matches after: 0–240 minutes (0 = off).'),
    }

    def _payload(self):
        from .models import Event, LiveTradingSettings
        cfg = LiveTradingSettings.load()
        held = Event.objects.exclude(live_hold_reason='').exclude(
            status__in=('FT', 'AET', 'PEN')).order_by('-live_hold_at')[:50]
        return {
            'live_enabled': cfg.live_enabled,
            **{f: getattr(cfg, f) for f in self.INTS},
            'live_min_odds': f'{cfg.live_min_odds:.2f}',
            'late_market_kinds': list(cfg.late_market_kinds or []),
            'late_market_choices': [{'kind': k, 'label': label} for k, label in LATE_MARKET_CHOICES],
            'held': [{'id': e.id, 'name': e.name, 'status': e.status, 'elapsed': e.elapsed,
                      'reason': e.live_hold_reason, 'held_at': e.live_hold_at} for e in held],
        }

    def get(self, request):
        return Response(self._payload())

    def put(self, request):
        from decimal import Decimal, InvalidOperation

        from apps.accounts import services as accounts_services
        from .models import LiveTradingSettings
        cfg = LiveTradingSettings.load()
        old_lock = cfg.lock_minute
        try:
            for f in self.INTS:
                if f in request.data:
                    setattr(cfg, f, int(request.data[f]))
            if 'live_enabled' in request.data:
                cfg.live_enabled = bool(request.data['live_enabled'])
            if 'live_min_odds' in request.data:
                cfg.live_min_odds = Decimal(str(request.data['live_min_odds'])).quantize(Decimal('0.01'))
            if 'late_market_kinds' in request.data:
                allowed = {k for k, _ in LATE_MARKET_CHOICES}
                kinds = request.data['late_market_kinds'] or []
                if not isinstance(kinds, list) or any(str(k) not in allowed for k in kinds):
                    raise ValueError
                cfg.late_market_kinds = sorted({str(k) for k in kinds})
        except (InvalidOperation, ValueError, TypeError):
            return Response({'detail': 'Enter whole numbers and a valid price.'}, status=status.HTTP_400_BAD_REQUEST)
        for f, (low, high, message) in self.INTS.items():
            if not low <= getattr(cfg, f) <= high:
                return Response({'detail': message}, status=status.HTTP_400_BAD_REQUEST)
        if cfg.live_min_odds != 0 and not Decimal('1') <= cfg.live_min_odds <= Decimal('3'):
            return Response({'detail': 'Lowest odds offered: 1.00–3.00 (0 = off).'}, status=status.HTTP_400_BAD_REQUEST)
        if cfg.late_market_kinds and cfg.late_minute <= cfg.lock_minute:
            return Response({'detail': 'The late markets minute must be after the closing minute.'},
                            status=status.HTTP_400_BAD_REQUEST)
        cfg.save()
        from . import live_guard
        if live_guard.final_minute() > old_lock:
            live_guard.release_locks(live_guard.final_minute())  # a later minute reopens matches the old one closed
        accounts_services.audit(None, 'live_trading_settings', request,
                                **{f: str(getattr(cfg, f)) for f in (*self.INTS, 'live_enabled', 'live_min_odds',
                                                                   'late_market_kinds')})
        return Response(self._payload())
