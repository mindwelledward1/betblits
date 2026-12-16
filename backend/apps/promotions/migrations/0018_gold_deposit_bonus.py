from decimal import Decimal as D

from django.db import migrations

NAME = 'Gold deposit Bonus'
# (min deposit, max deposit, number of free bets, value of each)
TIERS = [
    ('1.00', '2.99', 1, '0.50'),
    ('3.00', '8.99', 2, '1.00'),
    ('9.00', '14.99', 3, '1.00'),
    ('15.00', '24.99', 4, '1.00'),
    ('25.00', '39.99', 5, '1.00'),
    ('40.00', '54.99', 6, '1.00'),
    ('55.00', '99.00', 7, '1.00'),
    ('99.01', '199.00', 8, '1.00'),
    ('200.00', '299.00', 9, '1.00'),
    ('300.00', '1000.00', 1, '1.00'),
]


def add(apps, schema_editor):
    DepositBonus = apps.get_model('promotions', 'DepositBonus')
    if DepositBonus.objects.filter(name=NAME).exists():
        return
    for low, high, count, amount in TIERS:
        DepositBonus.objects.create(
            name=NAME, reward='freebet', active=True,
            min_deposit=D(low), max_deposit=D(high),
            freebet_count=count, freebet_amount=D(amount),
            freebet_max_win=D('0'), freebet_min_odds=D('1.50'), freebet_days=1,
            percent=D('0'), max_bonus=D('0'), limit='daily',
        )


def remove(apps, schema_editor):
    apps.get_model('promotions', 'DepositBonus').objects.filter(name=NAME).delete()


class Migration(migrations.Migration):
    dependencies = [('promotions', '0017_free_bets')]
    operations = [migrations.RunPython(add, remove)]
