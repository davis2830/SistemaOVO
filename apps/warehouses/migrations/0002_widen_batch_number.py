"""Widen InventoryBatch.batch_number from 30 to 50 chars for the new
LOT-CODE-YYYYMMDD-NNNN format with longer product codes."""
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("warehouses", "0001_initial"),
    ]

    operations = [
        migrations.AlterField(
            model_name="inventorybatch",
            name="batch_number",
            field=models.CharField(db_index=True, max_length=50, unique=True),
        ),
    ]
