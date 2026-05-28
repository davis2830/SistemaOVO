"""Base models for SistemaOVO — all models inherit from these."""
import uuid

from django.conf import settings
from django.db import models, transaction
from django.utils import timezone


class TimeStampedModel(models.Model):
    """Abstract base providing UUID PK, timestamps, audit fields, and soft-delete."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        related_name="+",
        on_delete=models.PROTECT,
    )
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        related_name="+",
        on_delete=models.PROTECT,
    )
    is_deleted = models.BooleanField(default=False, db_index=True)
    deleted_at = models.DateTimeField(null=True, blank=True)
    deleted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        related_name="+",
        on_delete=models.PROTECT,
    )

    class Meta:
        abstract = True

    def soft_delete(self, user):
        """Mark record as deleted without physical removal."""
        self.is_deleted = True
        self.deleted_at = timezone.now()
        self.deleted_by = user
        self.save(update_fields=["is_deleted", "deleted_at", "deleted_by", "updated_at"])

    def restore(self):
        """Restore a soft-deleted record."""
        self.is_deleted = False
        self.deleted_at = None
        self.deleted_by = None
        self.save(update_fields=["is_deleted", "deleted_at", "deleted_by", "updated_at"])


class ActiveManager(models.Manager):
    """Manager that filters out soft-deleted records by default."""

    def get_queryset(self):
        return super().get_queryset().filter(is_deleted=False)


class AuditLog(models.Model):
    """Append-only audit log. No UPDATE or DELETE allowed at DB level."""

    id = models.BigAutoField(primary_key=True)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        db_index=True,
    )
    action = models.CharField(max_length=10)  # CREATE / UPDATE / DELETE
    model_name = models.CharField(max_length=100, db_index=True)
    object_id = models.CharField(max_length=50, db_index=True)
    old_values = models.JSONField(null=True, blank=True)
    new_values = models.JSONField(null=True, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.TextField(null=True, blank=True)
    timestamp = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        db_table = "audit_logs"
        ordering = ["-timestamp"]

    def __str__(self):
        return f"{self.action} {self.model_name}:{self.object_id} by {self.user_id}"


class SequenceCounter(models.Model):
    """
    Per-prefix monotonic counter for generating document numbers
    (PED-YYYY-NNNNNN, EC-YYYY-NNNNNN, FAC-YYYY-NNNNNN, LOT-CODE-YYYYMMDD-NNNN).

    Replaces ``ORDER BY {col} DESC LIMIT 1`` lookups which had two bugs:
    1. Race condition: two concurrent transactions read the same "last"
       value and generated the same number.
    2. Lexicographic ordering: 9999 > 10000 alphabetically, so the
       sequence broke at the 10001st record.

    Use ``SequenceCounter.next(key)`` inside an outer transaction. It
    takes a row-level lock on the counter, increments and returns the
    new value.
    """

    key = models.CharField(max_length=80, unique=True, db_index=True)
    value = models.BigIntegerField(default=0)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "sequence_counters"

    def __str__(self):
        return f"{self.key} = {self.value}"

    @classmethod
    def next(cls, key: str) -> int:
        """Atomically increment and return the next value for ``key``."""
        with transaction.atomic():
            cls.objects.get_or_create(key=key, defaults={"value": 0})
            counter = cls.objects.select_for_update().get(key=key)
            counter.value += 1
            counter.save(update_fields=["value", "updated_at"])
            return counter.value
