"""Serializers for core models."""
from rest_framework import serializers

from .models import AuditLog


class AuditLogSerializer(serializers.ModelSerializer):
    user_username = serializers.CharField(source="user.username", read_only=True, default=None)

    class Meta:
        model = AuditLog
        fields = (
            "id",
            "user",
            "user_username",
            "action",
            "model_name",
            "object_id",
            "old_values",
            "new_values",
            "ip_address",
            "user_agent",
            "timestamp",
        )
        read_only_fields = fields
