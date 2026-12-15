"""Bring the default support answers in line with one wallet, free bets and no
withdrawal fee. An answer staff have edited is left as they wrote it."""
from django.db import migrations

CHANGES = [
    # (old question, old answer, new question, new answer)
    ('How do I withdraw my winnings?',
     'Withdraw from your *Winnings* wallet on the website: Account → Wallet → Withdraw. {chat_withdrawals}\n'
     'Minimum {min_withdrawal}, maximum {max_withdrawal} at once and {daily_withdrawal_max} a day. Your identity must be '
     'verified first. Our team pays withdrawals and you get a message when it is sent.',
     'How do I withdraw my winnings?',
     'Withdraw from your wallet on the website: Account → Wallet → Withdraw. {chat_withdrawals}\n'
     'Minimum {min_withdrawal}, maximum {max_withdrawal} at once and {daily_withdrawal_max} a day. Deposits must be '
     'bet before they can be withdrawn; winnings can go straight away. Your identity must be verified first. '
     'Our team pays withdrawals and you get a message when it is sent.'),
    ('What does it cost to withdraw?',
     'Withdrawing from *Winnings* costs {withdrawal_fee}. Withdrawing deposit money you haven’t played costs '
     '{deposit_withdrawal_fee}. The fee is shown before you confirm.',
     'What does it cost to withdraw?',
     'Withdrawals are free: there is *no fee*, you receive the full amount you ask for.'),
    ('How does the Bonus wallet work?',
     '{bonus_rules}\nSend *BONUS* to see yours.',
     'How do free bets work?',
     '{bonus_rules}\nSend *BONUS* to see yours.'),
    ('What are the betting limits?',
     '• Stake: {min_stake} to {max_stake} per ticket\n• Up to {max_selections} matches per ticket\n'
     '• Minimum ticket odds: {deposit_min_odds} (Deposit wallet), {bonus_min_odds} (Bonus wallet)\n'
     '• On WhatsApp: at most {chat_max_stake} per ticket and {chat_daily_cap} a day',
     'What are the betting limits?',
     '• Stake: {min_stake} to {max_stake} per ticket\n• Up to {max_selections} matches per ticket\n'
     '• Minimum ticket odds: {deposit_min_odds}\n'
     '• On WhatsApp: at most {chat_max_stake} per ticket and {chat_daily_cap} a day'),
]


def forwards(apps, schema_editor):
    Article = apps.get_model('chatbot', 'KnowledgeArticle')
    for old_q, old_a, new_q, new_a in CHANGES:
        Article.objects.filter(question=old_q, answer=old_a).update(question=new_q, answer=new_a)


def backwards(apps, schema_editor):
    Article = apps.get_model('chatbot', 'KnowledgeArticle')
    for old_q, old_a, new_q, new_a in CHANGES:
        Article.objects.filter(question=new_q, answer=new_a).update(question=old_q, answer=old_a)


class Migration(migrations.Migration):
    dependencies = [('chatbot', '0014_whatsapp_age_gate')]
    operations = [migrations.RunPython(forwards, backwards)]
