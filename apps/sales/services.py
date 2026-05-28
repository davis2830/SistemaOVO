"""Sales service layer — order creation, confirmation with stock reservation, dispatch."""
from decimal import ROUND_HALF_UP, Decimal

from django.db import transaction
from django.utils import timezone

from apps.core.exceptions import BusinessLogicError, InsufficientStock
from apps.credits.models import CreditAccount, CreditService
from apps.warehouses.models import InventoryBatch, InventoryService

TWOPLACES = Decimal("0.01")


def _q(value: Decimal) -> Decimal:
    """Quantize a monetary Decimal to 2 places, ROUND_HALF_UP."""
    return Decimal(value).quantize(TWOPLACES, rounding=ROUND_HALF_UP)


def _generate_order_number() -> str:
    """Generate next sequential order number: PED-YYYY-NNNNNN (6 digits, race-safe)."""
    from apps.core.models import SequenceCounter
    year = timezone.now().year
    seq = SequenceCounter.next(f"PED-{year}")
    return f"PED-{year}-{seq:06d}"


def calculate_item_totals(item_data, product):
    """Calculate base units and subtotal (quantized) for an order item."""
    display_qty = Decimal(item_data["display_qty"])
    unit_price = Decimal(item_data["unit_price"])
    discount_pct = Decimal(item_data.get("discount_pct", 0) or 0)

    qty_base = product.convert_to_base_units(display_qty, item_data["display_unit"])
    qty_base = Decimal(qty_base).quantize(TWOPLACES, rounding=ROUND_HALF_UP)

    subtotal = display_qty * unit_price
    if discount_pct > 0:
        subtotal *= (Decimal("1") - discount_pct / Decimal("100"))
    return qty_base, _q(subtotal)


@transaction.atomic
def create_sales_order(*, client, seller, warehouse, order_date, items_data,
                       payment_type="CONTADO", delivery_route=None,
                       delivery_date=None, discount=Decimal("0"), notes="", user=None):
    """
    Create a sales order in DRAFT status.
    items_data: list of dicts with product, display_unit, display_qty, unit_price, discount_pct
    """
    from .models import SalesOrder, SalesOrderItem

    order = SalesOrder.objects.create(
        order_number=_generate_order_number(),
        client=client,
        seller=seller,
        warehouse=warehouse,
        delivery_route=delivery_route,
        status="DRAFT",
        payment_type=payment_type,
        order_date=order_date,
        delivery_date=delivery_date,
        discount=discount,
        notes=notes,
        created_by=user,
        updated_by=user,
    )

    subtotal = Decimal("0")
    for item_data in items_data:
        product = item_data["product"]
        qty_base, item_subtotal = calculate_item_totals(item_data, product)

        SalesOrderItem.objects.create(
            order=order,
            product=product,
            display_unit=item_data["display_unit"],
            display_qty=item_data["display_qty"],
            qty_base_units=qty_base,
            unit_price=item_data["unit_price"],
            discount_pct=item_data.get("discount_pct", 0),
            subtotal=item_subtotal,
            created_by=user,
            updated_by=user,
        )
        subtotal += item_subtotal

    order.subtotal = _q(subtotal)
    order.discount = _q(discount)
    order.total = _q(subtotal - discount)
    order.save(update_fields=["subtotal", "discount", "total", "updated_at"])
    return order


@transaction.atomic
def confirm_order(order, user=None):
    """
    Confirm a DRAFT order:
    1. Validate stock availability (FIFO batch assignment)
    2. Reserve stock (deduct from batches), recording one
       SalesOrderItemBatch row per (item, batch) tuple consumed.
    3. If CREDITO, validate credit limit and charge.
    4. Transition to CONFIRMED.
    """
    from .models import SalesOrder, SalesOrderItemBatch

    if not order.can_transition_to("CONFIRMED"):
        raise BusinessLogicError(f"No se puede confirmar un pedido en estado {order.get_status_display()}.")

    locked_order = SalesOrder.objects.select_for_update().get(pk=order.pk)
    items = locked_order.items.select_related("product").all()

    for item in items:
        available = (
            InventoryBatch.objects
            .select_for_update()
            .filter(
                warehouse=locked_order.warehouse,
                product=item.product,
                status="ACTIVE",
                is_deleted=False,
                qty_remaining__gt=0,
            )
            .order_by("entry_date", "batch_number")
        )

        remaining_need = item.qty_base_units
        first_batch = None

        for batch in available:
            if remaining_need <= 0:
                break
            take = remaining_need if batch.qty_remaining >= remaining_need else batch.qty_remaining
            partial = batch.qty_remaining < remaining_need
            movement = InventoryService.record_exit(
                batch=batch,
                quantity=take,
                reference_type="SALE",
                reference_id=locked_order.pk,
                notes=(
                    f"Pedido {locked_order.order_number} (parcial)"
                    if partial else f"Pedido {locked_order.order_number}"
                ),
                user=user,
            )
            SalesOrderItemBatch.objects.create(
                item=item,
                batch=batch,
                qty_base_units=take,
                exit_movement=movement,
                created_by=user,
                updated_by=user,
            )
            if first_batch is None:
                first_batch = batch
            remaining_need -= take

        if remaining_need > 0:
            product = item.product
            base_label = product.unit_base_name or "Unidad"
            requested_label = product.get_unit_label(item.display_unit)
            try:
                missing_in_unit = product.convert_from_base_units(
                    remaining_need, item.display_unit,
                ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            except ValueError:
                missing_in_unit = remaining_need
            available_base = item.qty_base_units - remaining_need
            raise InsufficientStock(
                f"Stock insuficiente para {product.code} \u2014 {product.name}: "
                f"faltan {missing_in_unit} {requested_label} "
                f"({remaining_need} de {item.qty_base_units} {base_label} solicitadas; "
                f"disponibles {available_base} {base_label})."
            )

        # Keep item.batch as a backward-compatible hint pointing to the first
        # batch consumed. Source of truth is item.batch_allocations.
        item.batch = first_batch
        item.save(update_fields=["batch", "updated_at"])

    if locked_order.payment_type == "CREDITO":
        try:
            credit_account = CreditAccount.objects.get(
                client=locked_order.client, is_active=True, is_deleted=False,
            )
        except CreditAccount.DoesNotExist:
            raise BusinessLogicError("El cliente no tiene cuenta de crédito activa.")

        CreditService.charge(
            account=credit_account,
            amount=locked_order.total,
            reference_type="SALE",
            reference_id=locked_order.pk,
            reference_number=locked_order.order_number,
            notes=f"Pedido {locked_order.order_number}",
            user=user,
        )

    locked_order.status = "CONFIRMED"
    locked_order.updated_by = user
    locked_order.save(update_fields=["status", "updated_by", "updated_at"])
    return locked_order


@transaction.atomic
def cancel_order(order, notes="", user=None):
    """
    Cancel an order:
    - DRAFT: just mark as CANCELLED.
    - CONFIRMED/DISPATCHED: return stock to each batch using the exact
      quantities recorded in SalesOrderItemBatch (no inventory corruption
      from multi-batch consumption), and reverse the original credit
      CHARGE transaction (linked via `reverses=`) instead of issuing an
      arbitrary adjustment that wasn't tied to anything.
    """
    from apps.credits.models import CreditTransaction
    from .models import SalesOrder

    if not order.can_transition_to("CANCELLED"):
        raise BusinessLogicError(f"No se puede anular un pedido en estado {order.get_status_display()}.")

    locked_order = SalesOrder.objects.select_for_update().get(pk=order.pk)

    if locked_order.status in ("CONFIRMED", "DISPATCHED"):
        items = (
            locked_order.items
            .prefetch_related("batch_allocations__batch")
            .all()
        )
        for item in items:
            allocations = list(item.batch_allocations.filter(return_movement__isnull=True))
            if not allocations:
                # Legacy single-batch fallback (orders confirmed before the
                # multi-batch refactor only have item.batch set).
                if item.batch:
                    InventoryService.record_entry(
                        batch=item.batch,
                        quantity=item.qty_base_units,
                        reference_type="RETURN",
                        reference_id=locked_order.pk,
                        notes=f"Anulaci\u00f3n pedido {locked_order.order_number} (legacy)",
                        user=user,
                    )
                continue
            for alloc in allocations:
                return_movement = InventoryService.record_entry(
                    batch=alloc.batch,
                    quantity=alloc.qty_base_units,
                    reference_type="RETURN",
                    reference_id=locked_order.pk,
                    notes=f"Anulaci\u00f3n pedido {locked_order.order_number}",
                    user=user,
                )
                alloc.return_movement = return_movement
                alloc.updated_by = user
                alloc.save(update_fields=["return_movement", "updated_by", "updated_at"])

        if locked_order.payment_type == "CREDITO":
            try:
                original_charge = CreditTransaction.all_objects.get(
                    transaction_type="CHARGE",
                    reference_type="SALE",
                    reference_id=locked_order.pk,
                    reversed_by__isnull=True,
                )
            except CreditTransaction.DoesNotExist:
                raise BusinessLogicError(
                    f"No se encontr\u00f3 cargo de cr\u00e9dito reversible para el pedido "
                    f"{locked_order.order_number}. No se puede anular sin perder trazabilidad."
                )
            except CreditTransaction.MultipleObjectsReturned:
                raise BusinessLogicError(
                    f"Se encontraron m\u00faltiples cargos de cr\u00e9dito sin reversar para el "
                    f"pedido {locked_order.order_number}; reconciliar manualmente."
                )
            CreditService.reverse_charge(
                charge=original_charge,
                notes=f"Anulaci\u00f3n pedido {locked_order.order_number}",
                user=user,
            )

    locked_order.status = "CANCELLED"
    locked_order.notes = f"{locked_order.notes}\n[ANULADO] {notes}".strip()
    locked_order.updated_by = user
    locked_order.save(update_fields=["status", "notes", "updated_by", "updated_at"])
    return locked_order


@transaction.atomic
def transition_order(order, new_status, user=None):
    """Generic transition for DISPATCHED / DELIVERED states."""
    if not order.can_transition_to(new_status):
        raise BusinessLogicError(
            f"Transición inválida: {order.get_status_display()} → {new_status}"
        )
    order.status = new_status
    order.updated_by = user
    order.save(update_fields=["status", "updated_by", "updated_at"])
    return order
