"""Audit trail for User / Role / RolePermission.

These models don't inherit from ``TimeStampedModel`` so the generic
``apps.core.signals`` handlers do not see them.  We register explicit
handlers here so every CREATE / UPDATE / DELETE on RBAC entities ends up
in ``AuditLog`` — compliance gap closed.

Password hashes and ephemeral lockout counters are never written to
``AuditLog`` — only meaningful field changes show up in the trail.
"""
from django.db.models.signals import post_delete, post_save, pre_save
from django.dispatch import receiver

from apps.core.models import AuditLog
from apps.core.signals import (
    _get_client_ip,
    _get_field_values,
    get_current_request,
)

from .models import Role, RolePermission, User

# Routine / sensitive fields that should never be persisted in the audit
# log.  Password hashes are dangerous; lockout counters are noisy and
# part of normal login flow rather than human-driven changes.
_USER_REDACTED_FIELDS = frozenset(
    {
        "password",
        "failed_attempts",
        "locked_until",
        "last_login",
    }
)


def _filter_user_fields(values):
    """Strip redacted keys from a field-value dict (defensively, may be None)."""
    if not values:
        return values
    return {k: v for k, v in values.items() if k not in _USER_REDACTED_FIELDS}


def _audit_user_context():
    """Return (actor_user, ip, user_agent) from the active request, if any."""
    request = get_current_request()
    actor = None
    if request is not None and getattr(request, "user", None) is not None:
        if getattr(request.user, "is_authenticated", False):
            actor = request.user
    ip = _get_client_ip(request)
    ua = request.META.get("HTTP_USER_AGENT") if request is not None else None
    return actor, ip, ua


def _write_audit(action, instance, *, old_values=None, new_values=None):
    actor, ip, ua = _audit_user_context()
    AuditLog.objects.create(
        user=actor,
        action=action,
        model_name=type(instance).__name__,
        object_id=str(instance.pk),
        old_values=old_values,
        new_values=new_values,
        ip_address=ip,
        user_agent=ua,
    )


@receiver(pre_save, sender=User)
@receiver(pre_save, sender=Role)
@receiver(pre_save, sender=RolePermission)
def _capture_old_values(sender, instance, **kwargs):
    """Snapshot the pre-save state for diffing in ``_log_save``."""
    if instance.pk is None:
        instance._audit_old_values = None
        return
    try:
        previous = sender.objects.get(pk=instance.pk)
    except sender.DoesNotExist:
        instance._audit_old_values = None
        return
    instance._audit_old_values = _get_field_values(previous)


@receiver(post_save, sender=User)
@receiver(post_save, sender=Role)
@receiver(post_save, sender=RolePermission)
def _log_save(sender, instance, created, **kwargs):
    new_values = _get_field_values(instance)
    if sender is User:
        new_values = _filter_user_fields(new_values)

    if created:
        _write_audit("CREATE", instance, old_values=None, new_values=new_values)
        return

    old_values = getattr(instance, "_audit_old_values", None)
    if sender is User:
        old_values = _filter_user_fields(old_values)

    if old_values is None:
        # Lost the snapshot — record the post-state so something lands in
        # the trail rather than silently dropping the event.
        _write_audit("UPDATE", instance, old_values=None, new_values=new_values)
        return

    changed_keys = [k for k in new_values if old_values.get(k) != new_values[k]]
    if not changed_keys:
        return

    _write_audit(
        "UPDATE",
        instance,
        old_values={k: old_values.get(k) for k in changed_keys},
        new_values={k: new_values[k] for k in changed_keys},
    )


@receiver(post_delete, sender=User)
@receiver(post_delete, sender=Role)
@receiver(post_delete, sender=RolePermission)
def _log_delete(sender, instance, **kwargs):
    values = _get_field_values(instance)
    if sender is User:
        values = _filter_user_fields(values)
    _write_audit("DELETE", instance, old_values=values, new_values=None)
