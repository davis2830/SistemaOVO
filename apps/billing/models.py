"""Invoice models — FEL electronic invoicing for Guatemala."""
import uuid

from django.conf import settings
from django.db import models
from django.db.models import Q

from apps.core.models import ActiveManager, TimeStampedModel


class BillingProfile(models.Model):
    """Configuración del emisor SAT/FEL.

    Reemplaza los placeholders ``"CONFIGURAR"`` del ``xml_builder``.
    Solo puede existir un perfil con ``is_active=True`` (garantizado por
    constraint a nivel DB).  ``BillingProfile.get_active()`` devuelve el
    perfil que se usará al armar el XML.
    """

    IVA_AFFILIATIONS = [
        ("GEN", "General"),
        ("PEQ", "Pequeño Contribuyente"),
        ("EXENTO", "Exento"),
    ]

    FEL_PROVIDERS = [
        ("mock", "Mock (desarrollo)"),
        ("felgateway", "FEL Gateway (microservicio)"),
        ("infile", "Infile"),
        ("g4s", "G4S"),
        ("megaprint", "MegaPrint"),
        ("felplex", "FELPlex"),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)

    # Datos SAT del emisor
    nit = models.CharField(max_length=20, help_text="NIT del emisor (sin guiones).")
    legal_name = models.CharField(max_length=200, help_text="Razón social registrada en SAT.")
    commercial_name = models.CharField(max_length=200, help_text="Nombre comercial.")
    affiliation_iva = models.CharField(
        max_length=10, choices=IVA_AFFILIATIONS, default="GEN",
    )
    establishment_code = models.CharField(
        max_length=10, default="1",
        help_text="Código del establecimiento (default 1).",
    )

    # Dirección
    address = models.CharField(max_length=300)
    postal_code = models.CharField(max_length=10, default="01001")
    municipio = models.CharField(max_length=100, default="GUATEMALA")
    departamento = models.CharField(max_length=100, default="GUATEMALA")
    country = models.CharField(max_length=2, default="GT")

    # Contacto (se incluye en el XML como CorreoEmisor)
    contact_email = models.EmailField(blank=True, default="")
    contact_phone = models.CharField(max_length=30, blank=True, default="")

    # Certificador FEL
    fel_provider = models.CharField(
        max_length=30, choices=FEL_PROVIDERS, default="mock",
        help_text="Certificador FEL a usar.",
    )
    fel_provider_config = models.JSONField(
        default=dict, blank=True,
        help_text="API keys, endpoints y demás credenciales del certificador.",
    )

    is_active = models.BooleanField(default=False, db_index=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "billing_profiles"
        ordering = ["-is_active", "legal_name"]
        constraints = [
            # Solo un perfil activo a la vez (partial unique index, PostgreSQL).
            models.UniqueConstraint(
                fields=["is_active"],
                condition=Q(is_active=True),
                name="uniq_active_billing_profile",
            ),
        ]

    def __str__(self):
        flag = " (activo)" if self.is_active else ""
        return f"{self.commercial_name} — NIT {self.nit}{flag}"

    @classmethod
    def get_active(cls):
        """Devuelve el perfil activo o ``None`` si no hay ninguno."""
        return cls.objects.filter(is_active=True).first()


class Invoice(TimeStampedModel):
    """
    Electronic invoice (Factura Electrónica en Línea — FEL).
    Generated from a DELIVERED SalesOrder.
    """

    STATUS_CHOICES = [
        ("DRAFT", "Borrador"),
        ("CERTIFIED", "Certificada"),
        ("CANCELLED", "Anulada"),
        ("ERROR", "Error"),
    ]

    DOCUMENT_TYPES = [
        ("FACT", "Factura"),
        ("FCAM", "Factura Cambiaria"),
        ("FPEQ", "Factura Pequeño Contribuyente"),
        ("NCRE", "Nota de Crédito"),
        ("NDEB", "Nota de Débito"),
    ]

    invoice_number = models.CharField(max_length=30, unique=True, db_index=True, help_text="Auto: FAC-YYYY-NNNN")
    sales_order = models.ForeignKey(
        "sales.SalesOrder", on_delete=models.PROTECT, related_name="invoices",
    )
    client = models.ForeignKey(
        "clients.Client", on_delete=models.PROTECT, related_name="invoices",
    )
    document_type = models.CharField(max_length=4, choices=DOCUMENT_TYPES, default="FACT")
    status = models.CharField(max_length=15, choices=STATUS_CHOICES, default="DRAFT", db_index=True)
    invoice_date = models.DateField()

    # Totals
    subtotal = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    discount = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    total = models.DecimalField(max_digits=14, decimal_places=2, default=0)

    # FEL certification fields
    fel_uuid = models.CharField(max_length=80, blank=True, default="", db_index=True, help_text="UUID asignado por SAT.")
    fel_series = models.CharField(max_length=30, blank=True, default="")
    fel_number = models.CharField(max_length=30, blank=True, default="")
    fel_certification_date = models.DateTimeField(null=True, blank=True)
    fel_xml = models.TextField(blank=True, default="", help_text="XML firmado y certificado.")
    fel_provider = models.CharField(max_length=30, blank=True, default="", help_text="Certificador usado.")
    fel_gateway_invoice_id = models.CharField(
        max_length=64, blank=True, default="", db_index=True,
        help_text="ID interno del fel-gateway (cuando fel_provider='felgateway'). "
                  "Se usa para anulación porque el endpoint /v1/invoices/{id}/annul "
                  "del gateway requiere su propio UUID, no el UUID de SAT.",
    )
    fel_error_message = models.TextField(blank=True, default="")

    # Cancellation fields
    cancel_reason = models.TextField(blank=True, default="")
    cancel_date = models.DateTimeField(null=True, blank=True)
    cancel_fel_uuid = models.CharField(max_length=80, blank=True, default="")

    objects = ActiveManager()
    all_objects = models.Manager()

    class Meta:
        db_table = "invoices"
        ordering = ["-invoice_date", "-created_at"]
        constraints = [
            # Defensa en profundidad: un pedido no puede tener 2 facturas
            # activas a la vez.  Combinado con ``select_for_update`` sobre
            # el ``SalesOrder`` en ``create_invoice_from_order`` cierra la
            # race condition incluso si dos requests llegan a la vez.
            models.UniqueConstraint(
                fields=["sales_order"],
                condition=Q(status__in=["DRAFT", "CERTIFIED"]),
                name="uniq_active_invoice_per_order",
            ),
        ]

    def __str__(self):
        return f"{self.invoice_number} — {self.client.name}"


class InvoiceItem(TimeStampedModel):
    """Line items for an invoice."""

    invoice = models.ForeignKey(
        Invoice, on_delete=models.CASCADE, related_name="items",
    )
    product = models.ForeignKey(
        "catalog.Product", on_delete=models.PROTECT, related_name="invoice_items",
    )
    description = models.CharField(max_length=200)
    display_unit = models.CharField(max_length=20)
    display_qty = models.DecimalField(max_digits=12, decimal_places=2)
    unit_price = models.DecimalField(max_digits=12, decimal_places=4)
    discount = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    subtotal = models.DecimalField(max_digits=14, decimal_places=2)

    objects = ActiveManager()
    all_objects = models.Manager()

    class Meta:
        db_table = "invoice_items"
        ordering = ["invoice", "created_at"]

    def __str__(self):
        return f"{self.display_qty} {self.display_unit} {self.product.code}"
