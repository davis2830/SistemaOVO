"""Purchase entry service — creates batches and movements atomically."""
from decimal import ROUND_HALF_UP, Decimal

from django.db import transaction
from django.utils import timezone

from apps.warehouses.models import InventoryBatch, InventoryMovement

TWOPLACES = Decimal("0.01")


def _q(value) -> Decimal:
    """Quantize a monetary Decimal to 2 places, ROUND_HALF_UP."""
    return Decimal(value).quantize(TWOPLACES, rounding=ROUND_HALF_UP)


def _generate_entry_number() -> str:
    """Generate next sequential entry number: EC-YYYY-NNNNNN (6 digits, race-safe)."""
    from apps.core.models import SequenceCounter
    year = timezone.now().year
    seq = SequenceCounter.next(f"EC-{year}")
    return f"EC-{year}-{seq:06d}"


def _generate_batch_number(product_code: str) -> str:
    """Generate a unique batch number: LOT-PROD-YYYYMMDD-NNNN (4 digits, race-safe)."""
    from apps.core.models import SequenceCounter
    today = timezone.now().strftime("%Y%m%d")
    seq = SequenceCounter.next(f"LOT-{product_code}-{today}")
    return f"LOT-{product_code}-{today}-{seq:04d}"


@transaction.atomic
def process_purchase_entry(purchase_entry, items_data, user=None):
    """
    Process a purchase entry: for each item, create an InventoryBatch
    and an initial ENTRADA movement.

    items_data: list of dicts with keys: product, quantity_received, unit_cost, expiry_date (optional)
    """
    from .models import PurchaseEntryItem

    total = Decimal("0")
    for item_data in items_data:
        product = item_data["product"]
        qty = Decimal(item_data["quantity_received"])
        cost = Decimal(item_data["unit_cost"])
        subtotal = _q(qty * cost)

        batch = InventoryBatch.objects.create(
            batch_number=_generate_batch_number(product.code),
            warehouse=purchase_entry.warehouse,
            product=product,
            supplier=purchase_entry.supplier,
            qty_initial=qty,
            qty_remaining=qty,
            unit_cost=cost,
            entry_date=purchase_entry.entry_date,
            expiry_date=item_data.get("expiry_date"),
            created_by=user,
            updated_by=user,
        )

        InventoryMovement.objects.create(
            movement_type="ENTRADA",
            warehouse=purchase_entry.warehouse,
            product=product,
            batch=batch,
            quantity=qty,
            reference_type="PURCHASE",
            reference_id=purchase_entry.pk,
            notes=f"Compra {purchase_entry.entry_number}",
            created_by=user,
            updated_by=user,
        )

        PurchaseEntryItem.objects.create(
            purchase_entry=purchase_entry,
            product=product,
            quantity_received=qty,
            unit_cost=cost,
            subtotal=subtotal,
            expiry_date=item_data.get("expiry_date"),
            batch=batch,
            created_by=user,
            updated_by=user,
        )

        total += subtotal

    purchase_entry.total_cost = _q(total)
    purchase_entry.save(update_fields=["total_cost", "updated_at"])
    return purchase_entry
