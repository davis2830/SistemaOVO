"""Read-only audit log API for compliance review."""
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import filters, mixins, viewsets
from rest_framework.permissions import IsAuthenticated

from apps.users.permissions import IsAdmin

from .models import AuditLog
from .serializers import AuditLogSerializer


class AuditLogViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """``GET /api/v1/core/audit-logs/`` — read-only trail, admin only.

    Supported filters (querystring):

    - ``model_name`` (exact) — e.g. ``User``, ``Role``, ``RolePermission``
    - ``action`` (exact) — ``CREATE`` / ``UPDATE`` / ``DELETE``
    - ``user`` (exact UUID) — actor that performed the change
    - ``object_id`` (exact) — target row id
    - ``search`` — substring against ``object_id`` / ``model_name``
    - ``ordering`` — ``timestamp`` / ``-timestamp`` (default newest first)
    """

    queryset = AuditLog.objects.select_related("user").all()
    serializer_class = AuditLogSerializer
    permission_classes = (IsAuthenticated, IsAdmin)
    filter_backends = (DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter)
    filterset_fields = ("model_name", "action", "user", "object_id")
    search_fields = ("model_name", "object_id")
    ordering_fields = ("timestamp",)
    ordering = ("-timestamp",)
