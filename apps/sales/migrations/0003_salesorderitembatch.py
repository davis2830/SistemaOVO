"""Add SalesOrderItemBatch for multi-batch FIFO allocations."""
from decimal import Decimal

import django.core.validators
import django.db.models.deletion
import uuid
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("sales", "0002_discount_pct_validators"),
        ("warehouses", "0001_initial"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="SalesOrderItemBatch",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("is_deleted", models.BooleanField(db_index=True, default=False)),
                ("deleted_at", models.DateTimeField(blank=True, null=True)),
                (
                    "qty_base_units",
                    models.DecimalField(
                        decimal_places=2,
                        help_text="Cantidad consumida de este lote, en unidades base.",
                        max_digits=12,
                        validators=[django.core.validators.MinValueValidator(Decimal("0.01"))],
                    ),
                ),
                (
                    "batch",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="sales_item_allocations",
                        to="warehouses.inventorybatch",
                    ),
                ),
                (
                    "created_by",
                    models.ForeignKey(
                        blank=True, null=True, on_delete=django.db.models.deletion.PROTECT,
                        related_name="+", to=settings.AUTH_USER_MODEL,
                    ),
                ),
                (
                    "deleted_by",
                    models.ForeignKey(
                        blank=True, null=True, on_delete=django.db.models.deletion.PROTECT,
                        related_name="+", to=settings.AUTH_USER_MODEL,
                    ),
                ),
                (
                    "exit_movement",
                    models.ForeignKey(
                        help_text="Movimiento SALIDA generado al confirmar.",
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="sales_exit_allocations",
                        to="warehouses.inventorymovement",
                    ),
                ),
                (
                    "item",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="batch_allocations",
                        to="sales.salesorderitem",
                    ),
                ),
                (
                    "return_movement",
                    models.ForeignKey(
                        blank=True, null=True, on_delete=django.db.models.deletion.PROTECT,
                        related_name="sales_return_allocations", to="warehouses.inventorymovement",
                        help_text="Movimiento ENTRADA generado al anular (si aplica).",
                    ),
                ),
                (
                    "updated_by",
                    models.ForeignKey(
                        blank=True, null=True, on_delete=django.db.models.deletion.PROTECT,
                        related_name="+", to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            options={
                "db_table": "sales_order_item_batches",
                "ordering": ["item", "created_at"],
            },
        ),
        migrations.AddConstraint(
            model_name="salesorderitembatch",
            constraint=models.CheckConstraint(
                condition=models.Q(("qty_base_units__gt", 0)),
                name="sales_item_batch_qty_positive",
            ),
        ),
    ]
