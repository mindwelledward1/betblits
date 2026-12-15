"""Replace Paynow with DisCHub as the live payment gateway.

A gateway saved as Paynow becomes DisCHub, so the site keeps refusing to take
deposits through the test processor (which credits without taking money): until
the DisCHub API key and merchant email are saved, deposits are refused.
"""
from django.db import migrations, models


def paynow_to_dischub(apps, schema_editor):
    PaymentGateway = apps.get_model('wallet', 'PaymentGateway')
    PaymentGateway.objects.filter(provider='paynow').update(provider='dischub')


class Migration(migrations.Migration):

    dependencies = [
        ('wallet', '0026_max_picks_per_match'),
    ]

    operations = [
        migrations.AlterField(
            model_name='paymentgateway',
            name='provider',
            field=models.CharField(
                blank=True, default='', max_length=10,
                choices=[('', 'Use the server setting'), ('stub', 'Test processor (no money moves)'),
                         ('dischub', 'DisCHub'), ('paynow', 'Paynow (removed)')],
            ),
        ),
        migrations.RunPython(paynow_to_dischub, migrations.RunPython.noop),
        migrations.RemoveField(model_name='paymentgateway', name='paynow_integration_id'),
        migrations.RemoveField(model_name='paymentgateway', name='paynow_integration_key'),
        migrations.RemoveField(model_name='paymentgateway', name='paynow_auth_email'),
        migrations.AddField(
            model_name='paymentgateway', name='dischub_api_key',
            field=models.CharField(blank=True, max_length=200),
        ),
        migrations.AddField(
            model_name='paymentgateway', name='dischub_merchant_email',
            field=models.EmailField(blank=True, max_length=254),
        ),
        migrations.AddField(
            model_name='paymentgateway', name='dischub_recipient_name',
            field=models.CharField(blank=True, max_length=100),
        ),
        migrations.AlterField(
            model_name='paymentgateway',
            name='provider',
            field=models.CharField(
                blank=True, default='', max_length=10,
                choices=[('', 'Use the server setting'), ('stub', 'Test processor (no money moves)'),
                         ('dischub', 'DisCHub')],
            ),
        ),
        migrations.AddField(
            model_name='paymenttransaction', name='qr_code',
            field=models.TextField(blank=True),
        ),
        migrations.AlterField(
            model_name='paymenttransaction', name='provider',
            field=models.CharField(default='dischub', max_length=20),
        ),
    ]
