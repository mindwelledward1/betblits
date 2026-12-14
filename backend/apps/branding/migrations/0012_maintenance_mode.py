from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("branding", "0011_page_loader_seconds"),
    ]

    operations = [
        migrations.CreateModel(
            name="MaintenanceMode",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("enabled", models.BooleanField(default=False)),
                ("message", models.TextField(blank=True, default="", max_length=600)),
                ("starts_at", models.DateTimeField(blank=True, null=True)),
                ("ends_at", models.DateTimeField(blank=True, null=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("updated_by_username", models.CharField(blank=True, max_length=150)),
            ],
            options={
                "db_table": "branding_maintenance_mode",
            },
        ),
    ]
