"""Billing service layer — invoice creation, FEL certification, cancellation."""
import logging
from decimal import ROUND_HALF_UP, Decimal

from django.db import transaction
from django.utils import timezone

from apps.core.exceptions import BusinessLogicError
from apps.sales.models import SalesOrder

from .fel_providers.base import FELProvider
from .fel_providers.felgateway_provider import (
    FelGatewayConfigError,
    FelGatewayProvider,
)
from .fel_providers.mock_provider import MockFELProvider
from .xml_builder import build_invoice_xml

TWOPLACES = Decimal("0.01")

logger = logging.getLogger(__name__)


def _q(value) -> Decimal:
    """Quantize a monetary Decimal to 2 places, ROUND_HALF_UP."""
    return Decimal(value).quantize(TWOPLACES, rounding=ROUND_HALF_UP)


def _get_fel_provider() -> FELProvider:
    """
    Return the configured FEL provider.

    Reads ``BillingProfile.get_active().fel_provider`` to dispatch to the
    correct backend. Falls back to ``MockFELProvider`` if no profile is
    configured (development convenience — production code paths still
    raise via ``xml_builder`` if the profile is missing).

    Known providers:

    * ``mock`` → ``MockFELProvider`` (default for dev)
    * ``felgateway`` → ``FelGatewayProvider`` (microservicio que abstrae
      FELplex / INFILE / Digifact)
    * ``infile`` / ``g4s`` / ``megaprint`` / ``felplex`` → TODO
      (caen al mock por ahora para no romper el flujo)
    """
    from .models import BillingProfile

    profile = BillingProfile.get_active()
    if profile is None:
        return MockFELProvider()

    if profile.fel_provider == "felgateway":
        try:
            return FelGatewayProvider(profile.fel_provider_config or {})
        except FelGatewayConfigError:
            logger.exception(
                "FelGatewayProvider mal configurado en BillingProfile %s; "
                "no se puede certificar.", profile.pk,
            )
            raise

    if profile.fel_provider == "mock":
        return MockFELProvider()

    # TODO: instanciar el provider real cuando se integre Infile/G4S/etc.
    # Por ahora dispatch al mock para no romper el flujo durante desarrollo.
    return MockFELProvider()


def _generate_invoice_number() -> str:
    """Generate next sequential invoice number: FAC-YYYY-NNNNNN (6 digits, race-safe)."""
    from apps.core.models import SequenceCounter
    year = timezone.now().year
    seq = SequenceCounter.next(f"FAC-{year}")
    return f"FAC-{year}-{seq:06d}"


@transaction.atomic
def create_invoice_from_order(order, user=None):
    """
    Generate an invoice from a DELIVERED sales order.
    Copies items from the order to invoice items.

    Race-safety: re-fetches the order with ``select_for_update`` so two
    concurrent requests cannot both pass the "no active invoice exists"
    check and end up inserting twice.  A partial unique index on
    ``Invoice(sales_order)`` for active statuses is the second line of
    defense at the DB level.
    """
    from .models import Invoice, InvoiceItem

    # Lock the order row for the duration of the transaction.  Cualquier
    # otro INSERT/UPDATE de factura sobre este pedido se serializa aquí.
    try:
        locked_order = (
            SalesOrder.objects
            .select_for_update()
            .get(pk=order.pk)
        )
    except SalesOrder.DoesNotExist:
        raise BusinessLogicError("Pedido no encontrado.")

    if locked_order.status != "DELIVERED":
        raise BusinessLogicError(
            f"Solo se pueden facturar pedidos ENTREGADOS. Estado actual: {locked_order.get_status_display()}"
        )

    if locked_order.invoices.filter(status__in=["DRAFT", "CERTIFIED"]).exists():
        raise BusinessLogicError("Este pedido ya tiene una factura activa.")

    invoice = Invoice.objects.create(
        invoice_number=_generate_invoice_number(),
        sales_order=locked_order,
        client=locked_order.client,
        document_type="FACT",
        invoice_date=timezone.now().date(),
        subtotal=_q(locked_order.subtotal),
        discount=_q(locked_order.discount),
        total=_q(locked_order.total),
        created_by=user,
        updated_by=user,
    )

    for order_item in locked_order.items.select_related("product").all():
        InvoiceItem.objects.create(
            invoice=invoice,
            product=order_item.product,
            description=f"{order_item.product.name} ({order_item.display_unit})",
            display_unit=order_item.display_unit,
            display_qty=order_item.display_qty,
            unit_price=order_item.unit_price,
            discount=Decimal("0"),
            subtotal=_q(order_item.subtotal),
            created_by=user,
            updated_by=user,
        )

    return invoice


def certify_invoice(invoice, user=None):
    """Send invoice to FEL provider for certification.

    Flow:
      1. Pre-flight (atomic, locked): validar que la factura está en
         DRAFT y que la orden sigue en DELIVERED.  Si no, raise antes
         de gastar la llamada al certificador.
      2. Build XML + call provider (sin lock — la llamada es lenta y
         no debemos retener bloqueos DB durante I/O externa).
      3. Apply result (atomic, locked): re-validar la orden, persistir
         resultado del certificador y transicionar la orden a INVOICED.
         Si la orden cambió de estado entre 1 y 3, **falla loud** con
         ``BusinessLogicError`` y la transacción se revierte: la
         factura queda en DRAFT, no en CERTIFIED a medias.
    """
    from .models import Invoice

    # === FASE 1: pre-flight + lock ===
    with transaction.atomic():
        locked = Invoice.objects.select_for_update().get(pk=invoice.pk)
        if locked.status != "DRAFT":
            raise BusinessLogicError(
                f"Solo se pueden certificar facturas en BORRADOR. Estado: {locked.status}"
            )

        order = (
            SalesOrder.objects
            .select_for_update()
            .get(pk=locked.sales_order_id)
        )
        if order.status != "DELIVERED":
            raise BusinessLogicError(
                f"No se puede certificar: el pedido cambió a {order.get_status_display()}. "
                f"Solo se certifican pedidos ENTREGADOS."
            )

        # Snapshot del XML armado dentro del lock (datos consistentes).
        xml = build_invoice_xml(locked)

    # === FASE 2: llamar al certificador (sin lock — I/O lenta) ===
    provider = _get_fel_provider()
    result = provider.certify(invoice=locked, xml=xml)

    # === FASE 3: aplicar resultado bajo lock ===
    with transaction.atomic():
        locked = Invoice.objects.select_for_update().get(pk=invoice.pk)

        if locked.status != "DRAFT":
            # Otro proceso ya terminó esta certificación.  No tocar.
            logger.warning(
                "certify_invoice: factura %s ya no está en DRAFT (estado=%s); "
                "ignoramos el resultado del certificador.",
                locked.invoice_number, locked.status,
            )
            return locked

        if result.success:
            locked.status = "CERTIFIED"
            locked.fel_uuid = result.uuid
            locked.fel_series = result.series
            locked.fel_number = result.number
            locked.fel_xml = result.signed_xml
            locked.fel_provider = provider.provider_name
            locked.fel_gateway_invoice_id = result.provider_invoice_id
            locked.fel_certification_date = timezone.now()
            locked.fel_error_message = ""

            # Lock + validate the order one more time before transitioning.
            order = (
                SalesOrder.objects
                .select_for_update()
                .get(pk=locked.sales_order_id)
            )
            if order.status != "DELIVERED" or not order.can_transition_to("INVOICED"):
                # Estado de la orden cambió entre fase 1 y fase 3.  Falla loud
                # — la transacción se revierte completa (factura queda en DRAFT)
                # para evitar inconsistencia factura-CERTIFIED / orden-OTROESTADO.
                raise BusinessLogicError(
                    f"El pedido cambió de estado durante la certificación "
                    f"(ahora: {order.get_status_display()}). "
                    f"La certificación se ha revertido; reintente cuando el "
                    f"pedido vuelva a ENTREGADO."
                )

            order.status = "INVOICED"
            order.updated_by = user
            order.save(update_fields=["status", "updated_by", "updated_at"])
        else:
            locked.status = "ERROR"
            locked.fel_error_message = result.error_message
            locked.fel_provider = provider.provider_name

        locked.updated_by = user
        locked.save(update_fields=[
            "status", "fel_uuid", "fel_series", "fel_number", "fel_xml",
            "fel_provider", "fel_gateway_invoice_id",
            "fel_certification_date", "fel_error_message",
            "updated_by", "updated_at",
        ])
        return locked


@transaction.atomic
def cancel_invoice(invoice, reason, user=None):
    """Cancel a certified invoice via FEL provider."""
    from .models import Invoice

    if invoice.status != "CERTIFIED":
        raise BusinessLogicError("Solo se pueden anular facturas CERTIFICADAS.")

    if not reason.strip():
        raise BusinessLogicError("Se requiere motivo de anulación.")

    locked = Invoice.objects.select_for_update().get(pk=invoice.pk)
    provider = _get_fel_provider()

    result = provider.cancel(invoice=locked, reason=reason)

    if result.success:
        locked.status = "CANCELLED"
        locked.cancel_reason = reason
        locked.cancel_date = timezone.now()
        locked.cancel_fel_uuid = result.cancel_uuid
    else:
        locked.fel_error_message = f"Error al anular: {result.error_message}"

    locked.updated_by = user
    locked.save(update_fields=[
        "status", "cancel_reason", "cancel_date", "cancel_fel_uuid",
        "fel_error_message", "updated_by", "updated_at",
    ])
    return locked
