"""One wallet: move every player's Winnings into their wallet (the Deposit
bucket), forfeit every Bonus balance, and cancel tickets still open on Bonus
money (no refund: the bonus is gone). Each player is told.

Runs once; written as ledger entries, so the history shows what moved."""
from decimal import Decimal

from django.db import migrations
from django.db.models import Q

OPEN = ('pending', 'accepting', 'open')


def merge(apps, schema_editor):
    Wallet = apps.get_model('wallet', 'Wallet')
    LedgerEntry = apps.get_model('wallet', 'LedgerEntry')
    BonusRollover = apps.get_model('wallet', 'BonusRollover')
    Notification = apps.get_model('notifications', 'Notification')
    Bet = apps.get_model('sportsbook', 'Bet')
    BetSlip = apps.get_model('sportsbook', 'BetSlip')
    zero = Decimal('0.00')
    told = {}

    for w in Wallet.objects.filter(Q(winnings_balance__gt=0) | Q(bonus_balance__gt=0)).order_by('pk'):
        win, bonus = w.winnings_balance, w.bonus_balance
        if win > 0:
            LedgerEntry.objects.create(wallet=w, idempotency_key=f'one-wallet:{w.pk}:winnings-out', amount=-win,
                                       kind='wallet_merge', bucket='winnings', reference='one-wallet')
            LedgerEntry.objects.create(wallet=w, idempotency_key=f'one-wallet:{w.pk}:winnings-in', amount=win,
                                       kind='wallet_merge', bucket='deposit', reference='one-wallet')
        if bonus > 0:
            LedgerEntry.objects.create(wallet=w, idempotency_key=f'one-wallet:{w.pk}:bonus-forfeit', amount=-bonus,
                                       kind='bonus_forfeit', bucket='bonus', reference='one-wallet')
            told.setdefault(w.player_id, []).append(f'your ${bonus:.2f} bonus balance has been removed')
        Wallet.objects.filter(pk=w.pk).update(
            deposit_balance=w.deposit_balance + win, winnings_balance=zero, bonus_balance=zero,
            balance=w.deposit_balance + win)
    BonusRollover.objects.update(wins=0, credited=zero, aviator_profit=zero)

    for model, label in ((Bet, 'bet'), (BetSlip, 'multiple')):
        for t in model.objects.filter(wallet='bonus', status__in=OPEN):
            model.objects.filter(pk=t.pk).update(status='void', payout=zero)
            if t.player_id:
                told.setdefault(t.player_id, []).append(f'your bonus {label} #{t.pk} has been cancelled')

    for player_id, what in told.items():
        Notification.objects.create(
            player_id=player_id, kind='account_alert', title='You now have one wallet',
            body=('All your money is now in one wallet. Bonus money is no longer used: '
                  + '; '.join(what) + '. Deposit promotions now give free bets.'))


class Migration(migrations.Migration):
    dependencies = [
        ('wallet', '0028_one_wallet_rules'),
        ('sportsbook', '0041_bet_free_bet_betslip_free_bet'),
        ('notifications', '0002_rename_notif_player_read_idx_notificatio_player__3ede4c_idx'),
    ]
    operations = [migrations.RunPython(merge, migrations.RunPython.noop)]
