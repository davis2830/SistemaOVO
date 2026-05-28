"""Flexible product units: add unit_kind, custom labels and enable_* flags."""
import django.core.validators
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("catalog", "0002_initial"),
    ]

    operations = [
        migrations.AddField(
            model_name="product",
            name="unit_kind",
            field=models.CharField(
                choices=[
                    ("EGGS", "Huevos"),
                    ("WEIGHT", "Peso"),
                    ("VOLUME", "Volumen"),
                    ("PIECE", "Pieza"),
                    ("OTHER", "Otro"),
                ],
                default="EGGS",
                help_text="Tipo de unidad del producto (huevos, peso, volumen, etc.).",
                max_length=10,
            ),
        ),
        migrations.AddField(
            model_name="product",
            name="unit_base_name",
            field=models.CharField(
                default="Unidad",
                help_text="Etiqueta visible para la unidad base (ej. 'Unidad', 'Kg', 'Litro').",
                max_length=40,
            ),
        ),
        migrations.AddField(
            model_name="product",
            name="unit_secondary_name",
            field=models.CharField(
                default="Cart\u00f3n",
                blank=True,
                help_text="Etiqueta visible para la unidad secundaria (ej. 'Cart\u00f3n', 'Bolsa').",
                max_length=40,
            ),
        ),
        migrations.AddField(
            model_name="product",
            name="unit_tertiary_name",
            field=models.CharField(
                default="Caja",
                blank=True,
                help_text="Etiqueta visible para la unidad terciaria (ej. 'Caja', 'Tambo', 'Saco').",
                max_length=40,
            ),
        ),
        migrations.AddField(
            model_name="product",
            name="enable_secondary_unit",
            field=models.BooleanField(
                default=True,
                help_text="Si el producto se vende en presentaci\u00f3n secundaria.",
            ),
        ),
        migrations.AddField(
            model_name="product",
            name="enable_tertiary_unit",
            field=models.BooleanField(
                default=True,
                help_text="Si el producto se vende en presentaci\u00f3n terciaria.",
            ),
        ),
        migrations.AlterField(
            model_name="product",
            name="units_per_carton",
            field=models.PositiveIntegerField(
                default=30,
                help_text="Unidades base contenidas en una unidad secundaria.",
                validators=[django.core.validators.MinValueValidator(1)],
            ),
        ),
        migrations.AlterField(
            model_name="product",
            name="cartons_per_box",
            field=models.PositiveIntegerField(
                default=24,
                help_text="Unidades secundarias contenidas en una unidad terciaria.",
                validators=[django.core.validators.MinValueValidator(1)],
            ),
        ),
        migrations.AlterField(
            model_name="product",
            name="base_unit",
            field=models.CharField(
                choices=[
                    ("UNIDAD", "Unidad base"),
                    ("CARTON", "Unidad secundaria"),
                    ("CAJA", "Unidad terciaria"),
                ],
                default="UNIDAD",
                max_length=20,
            ),
        ),
        migrations.AlterField(
            model_name="pricelistitem",
            name="unit",
            field=models.CharField(
                choices=[
                    ("UNIDAD", "Unidad base"),
                    ("CARTON", "Unidad secundaria"),
                    ("CAJA", "Unidad terciaria"),
                ],
                max_length=20,
            ),
        ),
    ]
