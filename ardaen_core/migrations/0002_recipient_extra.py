from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("ardaen_core", "0001_initial")]

    operations = [
        migrations.AddField(
            model_name="recipient",
            name="extra",
            field=models.JSONField(
                blank=True, default=dict,
                help_text="Wat de verzendhaak van het platform nodig heeft bij deze rij: koppen, tags, metadata, "
                          "trackingkeuze. Het pakket leest dit niet.",
            ),
        ),
    ]
