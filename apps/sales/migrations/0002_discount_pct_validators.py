"""Add validators and CheckConstraint for SalesOrderItem.discount_pct (0-100)."""
from decimal import Decimal

import django.core.validators
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("sales", "0001_initial"),
    ]

    operations = [
        migrations.AlterField(
            model_name="salesorderitem",
            name="discount_pct",
            field=models.DecimalField(
                decimal_places=2,
                default=Decimal("0"),
                help_text="Porcentaje de descuento por l\u00ednea (0 a 100).",
                max_digits=5,
                validators=[
                    django.core.validators.MinValueValidator(Decimal("0")),
                    django.core.validators.MaxValueValidator(Decimal("100")),
                ],
            ),
        ),
        migrations.AddConstraint(
            model_name="salesorderitem",
            constraint=models.CheckConstraint(
                condition=models.Q(("discount_pct__gte", 0))
                & models.Q(("discount_pct__lte", 100)),
                name="sales_item_discount_pct_0_100",
            ),
        ),
    ]
