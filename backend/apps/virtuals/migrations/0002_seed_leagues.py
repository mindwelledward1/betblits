from django.db import migrations


def seed(apps, schema_editor):
    from apps.virtuals.data import LEAGUES, TEAMS
    League = apps.get_model('virtuals', 'VirtualLeague')
    Team = apps.get_model('virtuals', 'VirtualTeam')
    for i, (code, name, country, color) in enumerate(LEAGUES):
        league, _ = League.objects.get_or_create(code=code, defaults=dict(name=name, country=country, color=color, sort_order=i))
        if league.teams.exists():
            continue
        Team.objects.bulk_create([
            Team(league=league, name=t, short_name=s, rating=r, color=c1, color2=c2)
            for t, s, r, c1, c2 in TEAMS[code]
        ])


class Migration(migrations.Migration):
    dependencies = [('virtuals', '0001_initial')]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
