"""Billing API views."""
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.sales.models import SalesOrder
from apps.users.permissions import IsAdmin, ModulePermission

from .models import BillingProfile, Invoice
from .serializers import (
    BillingProfileSerializer,
    CancelInvoiceSerializer,
    CreateInvoiceSerializer,
    InvoiceSerializer,
)
from .services import cancel_invoice, certify_invoice, create_invoice_from_order


class BillingProfileViewSet(viewsets.ModelViewSet):
    """CRUD del perfil de facturación SAT/FEL (único admin)."""

    queryset = BillingProfile.objects.all()
    serializer_class = BillingProfileSerializer
    permission_classes = (IsAuthenticated, IsAdmin)
    ordering_fields = ("is_active", "legal_name", "created_at")

    @action(detail=False, methods=["get"], url_path="active")
    def active(self, request):
        """GET /api/v1/billing/billing-profiles/active/ — perfil activo o 404."""
        profile = BillingProfile.get_active()
        if profile is None:
            return Response(
                {
                    "success": False,
                    "error": {
                        "code": "NO_ACTIVE_PROFILE",
                        "message": "No hay un perfil de facturación activo.",
                    },
                },
                status=status.HTTP_404_NOT_FOUND,
            )
        return Response({"success": True, "data": BillingProfileSerializer(profile).data})


class InvoiceViewSet(viewsets.ModelViewSet):
    queryset = (
        Invoice.objects
        .select_related("client", "sales_order")
        .prefetch_related("items__product")
        .all()
    )
    serializer_class = InvoiceSerializer
    permission_classes = (IsAuthenticated, ModulePermission)
    permission_module = "billing"
    search_fields = ("invoice_number", "client__name", "client__nit", "fel_uuid")
    filterset_fields = ("status", "document_type", "client")
    ordering_fields = ("invoice_date", "total", "created_at")

    def update(self, request, *args, **kwargs):
        instance = self.get_object()
        if instance.status != "DRAFT":
            return Response(
                {
                    "success": False,
                    "error": {
                        "code": "INVOICE_NOT_EDITABLE",
                        "message": (
                            f"S\u00f3lo se pueden editar facturas en estado BORRADOR. "
                            f"Estado actual: {instance.get_status_display()}. "
                            f"Use /certify/ o /cancel/ para transicionar."
                        ),
                    },
                },
                status=status.HTTP_409_CONFLICT,
            )
        return super().update(request, *args, **kwargs)

    def partial_update(self, request, *args, **kwargs):
        return self.update(request, *args, **kwargs)

    def create(self, request, *args, **kwargs):
        serializer = CreateInvoiceSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        try:
            order = SalesOrder.objects.get(pk=serializer.validated_data["sales_order"])
        except SalesOrder.DoesNotExist:
            return Response(
                {"success": False, "error": {"code": "ORDER_NOT_FOUND", "message": "Pedido no encontrado."}},
                status=status.HTTP_404_NOT_FOUND,
            )

        invoice = create_invoice_from_order(order, user=request.user)
        result = InvoiceSerializer(
            Invoice.objects
            .select_related("client", "sales_order")
            .prefetch_related("items__product")
            .get(pk=invoice.pk)
        ).data
        return Response({"success": True, "data": result}, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"], url_path="certify")
    def certify(self, request, pk=None):
        """POST /api/v1/billing/invoices/{id}/certify/ — send to FEL."""
        invoice = self.get_object()
        certified = certify_invoice(invoice, user=request.user)
        result = InvoiceSerializer(
            Invoice.objects
            .select_related("client", "sales_order")
            .prefetch_related("items__product")
            .get(pk=certified.pk)
        ).data
        return Response({"success": True, "data": result})

    @action(detail=True, methods=["post"], url_path="cancel")
    def cancel_invoice(self, request, pk=None):
        """POST /api/v1/billing/invoices/{id}/cancel/ — cancel via FEL."""
        invoice = self.get_object()
        serializer = CancelInvoiceSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        cancelled = cancel_invoice(
            invoice,
            reason=serializer.validated_data["reason"],
            user=request.user,
        )
        result = InvoiceSerializer(
            Invoice.objects
            .select_related("client", "sales_order")
            .prefetch_related("items__product")
            .get(pk=cancelled.pk)
        ).data
        return Response({"success": True, "data": result})

    def perform_destroy(self, instance):
        if instance.status not in ("DRAFT", "CANCELLED"):
            from rest_framework.exceptions import ValidationError
            raise ValidationError({
                "code": "INVOICE_NOT_DELETABLE",
                "message": (
                    f"S\u00f3lo se pueden eliminar facturas en BORRADOR o ANULADO. "
                    f"Estado actual: {instance.get_status_display()}."
                ),
            })
        instance.soft_delete(self.request.user)
