from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0004_analysis_alert_review"),
    ]

    operations = [
        migrations.AddField(
            model_name="alert",
            name="fingerprint",
            field=models.CharField(blank=True, default="", max_length=64),
        ),
        migrations.AddConstraint(
            model_name="alert",
            constraint=models.UniqueConstraint(
                condition=models.Q(("fingerprint", ""), _negated=True),
                fields=("rule", "fingerprint"),
                name="unique_alert_rule_fingerprint",
            ),
        ),
    ]
