from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("banking", "0002_idempotencyrecord"),
    ]

    operations = [
        migrations.AddField(
            model_name="idempotencyrecord",
            name="request_fingerprint",
            field=models.CharField(blank=True, max_length=64, null=True),
        ),
    ]
