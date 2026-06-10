from django.contrib import admin

from .models import BillingProfile, Invoice, InvoiceItem


@admin.register(BillingProfile)
class BillingProfileAdmin(admin.ModelAdmin):
    list_display = (
        "commercial_name", "legal_name", "nit",
        "affiliation_iva", "fel_provider", "is_active",
    )
    list_filter = ("is_active", "affiliation_iva", "fel_provider")
    search_fields = ("commercial_name", "legal_name", "nit")
    fieldsets = (
        ("SAT", {"fields": ("nit", "legal_name", "commercial_name", "affiliation_iva", "establishment_code")}),
        ("Dirección", {"fields": ("address", "postal_code", "municipio", "departamento", "country")}),
        ("Contacto", {"fields": ("contact_email", "contact_phone")}),
        ("Certificador FEL", {"fields": ("fel_provider", "fel_provider_config")}),
        ("Estado", {"fields": ("is_active",)}),
    )


class InvoiceItemInline(admin.TabularInline):
    model = InvoiceItem
    extra = 0
    readonly_fields = ("subtotal",)


@admin.register(Invoice)
class InvoiceAdmin(admin.ModelAdmin):
    list_display = (
        "invoice_number", "client", "document_type", "status",
        "total", "fel_uuid", "invoice_date",
    )
    list_filter = ("status", "document_type", "fel_provider")
    search_fields = ("invoice_number", "client__name", "client__nit", "fel_uuid")
    inlines = [InvoiceItemInline]
    readonly_fields = (
        "invoice_number", "subtotal", "total",
        "fel_uuid", "fel_series", "fel_number", "fel_gateway_invoice_id",
        "fel_certification_date", "fel_xml",
    )
