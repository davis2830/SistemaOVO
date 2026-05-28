import django.core.validators
from decimal import Decimal
from django.db import migrations, models


PRODUCT_CODE_PREFIX = "PRD-"


def _seed_product_counter(apps, schema_editor):
    """Seed core.SequenceCounter['PRD-'] to max(numeric suffix) of existing
    products whose code matches ``PRD-NNNN`` so new auto-generated codes
    do not collide with historical ones.
    """
    Product = apps.get_model("catalog", "Product")
    SequenceCounter = apps.get_model("core", "SequenceCounter")
    max_seq = 0
    for code in Product.objects.values_list("code", flat=True):
        if not code or not code.startswith(PRODUCT_CODE_PREFIX):
            continue
        suffix = code[len(PRODUCT_CODE_PREFIX):]
        try:
            value = int(suffix)
        except ValueError:
            continue
        max_seq = max(max_seq, value)
    SequenceCounter.objects.update_or_create(
        key=PRODUCT_CODE_PREFIX,
        defaults={"value": max_seq},
    )


def _noop(apps, schema_editor):
    """Reverse step: keep the counter as-is."""


class Migration(migrations.Migration):

    dependencies = [
        ('catalog', '0003_product_flexible_units'),
        ('core', '0003_sequencecounter'),
    ]

    operations = [
        migrations.AddField(
            model_name='product',
            name='is_perishable',
            field=models.BooleanField(db_index=True, default=False, help_text='Si es True, las compras exigen fecha de vencimiento.'),
        ),
        migrations.AddField(
            model_name='product',
            name='precio_venta_sugerido',
            field=models.DecimalField(decimal_places=4, default=Decimal('0'), help_text='Precio de venta sugerido por unidad base (referencia, no obligatorio).', max_digits=12, validators=[django.core.validators.MinValueValidator(Decimal('0'))]),
        ),
        migrations.AddField(
            model_name='product',
            name='stock_minimo',
            field=models.DecimalField(decimal_places=2, default=Decimal('0'), help_text='Stock mínimo en unidades base para alertas de reposición.', max_digits=12, validators=[django.core.validators.MinValueValidator(Decimal('0'))]),
        ),
        migrations.AddField(
            model_name='product',
            name='vida_util_dias',
            field=models.PositiveIntegerField(blank=True, help_text='Vida útil sugerida en días. Usado para pre-rellenar el vencimiento en compras.', null=True),
        ),
        migrations.AlterField(
            model_name='product',
            name='code',
            field=models.CharField(blank=True, db_index=True, help_text='Generado automáticamente como PRD-NNNNNN si se deja vacío.', max_length=20, unique=True),
        ),
        migrations.RunPython(_seed_product_counter, _noop),
    ]
