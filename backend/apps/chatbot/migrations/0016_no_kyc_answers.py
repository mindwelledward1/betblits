"""No identity verification (KYC) any more: update the default support answers
that mention it. An answer staff have edited is left as they wrote it."""
from django.db import migrations

WITHDRAW_OLD = (
    'Withdraw from your wallet on the website: Account → Wallet → Withdraw. {chat_withdrawals}\n'
    'Minimum {min_withdrawal}, maximum {max_withdrawal} at once and {daily_withdrawal_max} a day. Deposits must be '
    'bet before they can be withdrawn; winnings can go straight away. Your identity must be verified first. '
    'Our team pays withdrawals and you get a message when it is sent.')
WITHDRAW_NEW = WITHDRAW_OLD.replace(' Your identity must be verified first.', '')

KYC_Q = 'How do I verify my identity (KYC)?'
KYC_OLD = ('On the website open Account → Verification and upload a clear photo of your ID. It is needed before your first '
           'withdrawal and is usually checked within a day. You get a message when it is done.')
KYC_NEW = 'You don’t need to verify your identity: there is no ID upload, and you can withdraw without it.'

SAFE_Q = 'Is BetBlits safe and legit?'
SAFE_OLD = ('Your balance, bets and withdrawals follow the same rules on WhatsApp and the website, withdrawals need your '
            'verified identity, and we never ask for your password or PIN. Full terms: {site_url}legal/terms')
SAFE_NEW = ('Your balance, bets and withdrawals follow the same rules on WhatsApp and the website, and we never ask '
            'for your password or PIN. Full terms: {site_url}legal/terms')


def forwards(apps, schema_editor):
    A = apps.get_model('chatbot', 'KnowledgeArticle')
    A.objects.filter(answer=WITHDRAW_OLD).update(answer=WITHDRAW_NEW)
    A.objects.filter(question=KYC_Q, answer=KYC_OLD).update(question='Do I need to verify my identity (KYC)?', answer=KYC_NEW)
    A.objects.filter(question=SAFE_Q, answer=SAFE_OLD).update(answer=SAFE_NEW)


def backwards(apps, schema_editor):
    A = apps.get_model('chatbot', 'KnowledgeArticle')
    A.objects.filter(answer=WITHDRAW_NEW).update(answer=WITHDRAW_OLD)
    A.objects.filter(question='Do I need to verify my identity (KYC)?', answer=KYC_NEW).update(question=KYC_Q, answer=KYC_OLD)
    A.objects.filter(question=SAFE_Q, answer=SAFE_NEW).update(answer=SAFE_OLD)


class Migration(migrations.Migration):
    dependencies = [('chatbot', '0015_one_wallet_answers')]
    operations = [migrations.RunPython(forwards, backwards)]
