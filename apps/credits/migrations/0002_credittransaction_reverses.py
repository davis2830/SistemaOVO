"""Add self-referential `reverses` FK to CreditTransaction for charge reversals."""
import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("credits", "0001_initial"),
    ]

    operations = [
        migrations.AddField(
            model_name="credittransaction",
            name="reverses",
            field=models.OneToOneField(
                blank=True,
                help_text="If set, this transaction reverses the referenced one.",
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="reversed_by",
                to="credits.credittransaction",
            ),
        ),
    ]
