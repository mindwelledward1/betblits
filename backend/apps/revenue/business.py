"""Business finance: the owner's capital and expenses, and the net profit
after expenses. Superusers (the owner) only."""
from datetime import date
from decimal import Decimal, InvalidOperation

from django.db.models import Sum
from rest_framework import status
from rest_framework.permissions import BasePermission
from rest_framework.response import Response
from rest_framework.views import APIView

from common import timeframes

from .models import BusinessEntry, ShareWallet


class IsOwner(BasePermission):
    message = 'Only the owner can see business finance.'

    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and request.user.is_superuser)


def _row(e: BusinessEntry) -> dict:
    return {
        'id': e.id, 'kind': e.kind, 'kind_label': e.get_kind_display(),
        'partner_id': e.partner_id, 'partner': (e.partner.label or f'Partner {e.partner.slot}') if e.partner else '',
        'category': e.category, 'amount': f'{e.amount:.2f}', 'date': e.date.isoformat(), 'note': e.note,
        'created_by': e.created_by.username if e.created_by else '',
    }


class BusinessFinanceView(APIView):
    """GET ?frame=… : entries, totals, betting profit and net profit for the period.
    POST {kind, partner_id?, category?, amount, date, note?} adds one."""
    permission_classes = [IsOwner]

    def get(self, request):
        from config.views import profit_summary
        q = request.query_params
        try:
            window = timeframes.resolve(q.get('frame') or 'this_month', start=q.get('start'), end=q.get('end'))
            profit = profit_summary(q.get('frame') or 'this_month', q.get('start'), q.get('end'))
        except timeframes.TimeframeError as exc:
            return Response({'detail': str(exc)}, status=400)
        from django.utils import timezone
        entries = BusinessEntry.objects.select_related('partner', 'created_by')
        from datetime import timedelta
        in_period = entries.filter(date__lte=timezone.localdate(window.end - timedelta(microseconds=1)))
        if window.start is not None:
            in_period = in_period.filter(date__gte=timezone.localdate(window.start))
        totals = {k: in_period.filter(kind=k).aggregate(v=Sum('amount'))['v'] or Decimal('0') for k in BusinessEntry.Kind.values}
        capital_all = entries.filter(kind='capital').aggregate(v=Sum('amount'))['v'] or Decimal('0')
        betting = Decimal(profit['profit'])
        net = betting - totals['expense']
        return Response({
            'label': window.label,
            'betting_profit': f'{betting:.2f}',
            'expenses': f'{totals["expense"]:.2f}',
            'capital': f'{totals["capital"]:.2f}',
            'capital_all_time': f'{capital_all:.2f}',
            'net_profit': f'{net:.2f}',
            'entries': [_row(e) for e in in_period[:500]],
            'partners': [{'id': w.id, 'label': w.label or f'Partner {w.slot}'} for w in ShareWallet.all_wallets()],
            'kinds': [{'value': v, 'label': l} for v, l in BusinessEntry.Kind.choices],
        })

    def post(self, request):
        d = request.data
        errors = {}
        kind = d.get('kind')
        if kind not in BusinessEntry.Kind.values:
            errors['kind'] = 'Choose money invested or an expense.'
        try:
            amount = Decimal(str(d.get('amount', '')).strip())
            if amount <= 0:
                raise InvalidOperation
        except (InvalidOperation, ValueError):
            errors['amount'] = 'Enter an amount above 0.'
        try:
            day = date.fromisoformat(str(d.get('date') or ''))
        except ValueError:
            errors['date'] = 'Pick a date.'
        partner = None
        if d.get('partner_id'):
            partner = ShareWallet.objects.filter(pk=d.get('partner_id')).first()
            if partner is None:
                errors['partner_id'] = 'Unknown partner.'
        if errors:
            return Response(errors, status=status.HTTP_400_BAD_REQUEST)
        e = BusinessEntry.objects.create(
            kind=kind, partner=partner, amount=amount.quantize(Decimal('0.01')), date=day,
            category=str(d.get('category') or '').strip()[:60]
            or ('Owner capital' if kind == 'capital' else 'General expense'),
            note=str(d.get('note') or '').strip()[:200], created_by=request.user,
        )
        return Response(_row(e), status=status.HTTP_201_CREATED)


class BusinessEntryView(APIView):
    """DELETE removes one entry (a mistake)."""
    permission_classes = [IsOwner]

    def delete(self, request, pk):
        deleted, _ = BusinessEntry.objects.filter(pk=pk).delete()
        return Response(status=204 if deleted else 404)
