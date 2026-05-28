"""Add SequenceCounter table and seed it from existing document numbers."""
from django.db import migrations, models


PREFIX_DATA = (
    # (app_label, model_name, field_name, parser)
    ("sales", "salesorder", "order_number", "year_yyyy_nnnn"),
    ("purchases", "purchaseentry", "entry_number", "year_yyyy_nnnn"),
    ("billing", "invoice", "invoice_number", "year_yyyy_nnnn"),
    ("warehouses", "inventorybatch", "batch_number", "lot_code_date_nnn"),
)


def _seed_counters(apps, schema_editor):
    """
    Walk through existing rows in sales/purchases/billing/warehouses to find
    the max seq per prefix-year (or prefix-code-date for batches) and seed
    the counter so the next generated number doesn't collide.
    """
    SequenceCounter = apps.get_model("core", "SequenceCounter")

    def upsert(key: str, value: int) -> None:
        if value <= 0:
            return
        obj, created = SequenceCounter.objects.get_or_create(
            key=key, defaults={"value": value},
        )
        if not created and value > obj.value:
            obj.value = value
            obj.save(update_fields=["value", "updated_at"])

    # PED-YYYY-NNNN / EC-YYYY-NNNN / FAC-YYYY-NNNN
    for app_label, model_name, field_name, parser in PREFIX_DATA:
        Model = apps.get_model(app_label, model_name)
        for value in Model.objects.values_list(field_name, flat=True):
            if not value:
                continue
            parts = value.split("-")
            if parser == "year_yyyy_nnnn" and len(parts) == 3:
                prefix, year, seq = parts
                try:
                    upsert(f"{prefix}-{year}", int(seq))
                except ValueError:
                    continue
            elif parser == "lot_code_date_nnn" and len(parts) == 4:
                lot, code, date, seq = parts
                try:
                    upsert(f"{lot}-{code}-{date}", int(seq))
                except ValueError:
                    continue


def _drop_counters(apps, schema_editor):
    """Reverse migration: empty the counters table (table itself is dropped by the schema op)."""
    SequenceCounter = apps.get_model("core", "SequenceCounter")
    SequenceCounter.objects.all().delete()


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0002_initial"),
        ("sales", "0003_salesorderitembatch"),
        ("purchases", "0001_initial"),
        ("billing", "0001_initial"),
        ("warehouses", "0001_initial"),
    ]

    operations = [
        migrations.CreateModel(
            name="SequenceCounter",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("key", models.CharField(db_index=True, max_length=80, unique=True)),
                ("value", models.BigIntegerField(default=0)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={
                "db_table": "sequence_counters",
            },
        ),
        migrations.RunPython(_seed_counters, _drop_counters),
    ]
