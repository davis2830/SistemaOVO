"""Add allow_credit_overrun toggle to CreditAccount."""
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("credits", "0002_credittransaction_reverses"),
    ]

    operations = [
        migrations.AddField(
            model_name="creditaccount",
            name="allow_credit_overrun",
            field=models.BooleanField(
                default=False,
                help_text=(
                    "Permite confirmar pedidos a crédito aunque excedan el "
                    "límite (decisión admin por cuenta)."
                ),
            ),
        ),
        migrations.AlterField(
            model_name="creditaccount",
            name="current_balance",
            field=models.DecimalField(
                decimal_places=2,
                default=0,
                help_text="Positive = client owes money; negative = saldo a favor.",
                max_digits=12,
            ),
        ),
    ]
