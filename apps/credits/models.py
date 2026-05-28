"""Credit accounts and payments — simplified accounts receivable."""
from decimal import Decimal

from django.conf import settings
from django.db import models, transaction

from apps.core.exceptions import BusinessLogicError
from apps.core.models import ActiveManager, TimeStampedModel


class CreditAccount(TimeStampedModel):
    """
    Credit account per client.
    One client can have one credit account with a credit limit.
    """

    client = models.OneToOneField(
        "clients.Client", on_delete=models.PROTECT, related_name="credit_account",
    )
    credit_limit = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    current_balance = models.DecimalField(
        max_digits=12, decimal_places=2, default=0,
        help_text="Positive = client owes money.",
    )
    is_active = models.BooleanField(default=True, db_index=True)

    objects = ActiveManager()
    all_objects = models.Manager()

    class Meta:
        db_table = "credit_accounts"
        ordering = ["client__name"]

    def __str__(self):
        return f"Crédito: {self.client.name} (Q{self.current_balance}/{self.credit_limit})"

    @property
    def available_credit(self) -> Decimal:
        return max(self.credit_limit - self.current_balance, Decimal("0"))

    @property
    def utilization_pct(self) -> float:
        if self.credit_limit == 0:
            return 0.0
        return float(self.current_balance / self.credit_limit * 100)


class CreditTransaction(TimeStampedModel):
    """
    Each financial event on a credit account.
    CHARGE increases balance (sale on credit).
    PAYMENT decreases balance.
    ADJUSTMENT can go either way.
    """

    TYPE_CHOICES = [
        ("CHARGE", "Cargo"),
        ("PAYMENT", "Pago"),
        ("ADJUSTMENT", "Ajuste"),
    ]

    PAYMENT_METHODS = [
        ("EFECTIVO", "Efectivo"),
        ("CHEQUE", "Cheque"),
        ("TRANSFERENCIA", "Transferencia"),
        ("DEPOSITO", "Depósito"),
    ]

    account = models.ForeignKey(
        CreditAccount, on_delete=models.PROTECT, related_name="transactions",
    )
    transaction_type = models.CharField(max_length=15, choices=TYPE_CHOICES)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    balance_after = models.DecimalField(max_digits=12, decimal_places=2)
    payment_method = models.CharField(
        max_length=20, choices=PAYMENT_METHODS, blank=True, default="",
    )
    reference_type = models.CharField(max_length=20, blank=True, default="", help_text="e.g. INVOICE, MANUAL")
    reference_id = models.UUIDField(null=True, blank=True, help_text="ID of source document.")
    reference_number = models.CharField(max_length=50, blank=True, default="")
    notes = models.TextField(blank=True, default="")
    reverses = models.OneToOneField(
        "self", null=True, blank=True, on_delete=models.PROTECT,
        related_name="reversed_by",
        help_text="If set, this transaction reverses the referenced one.",
    )

    objects = ActiveManager()
    all_objects = models.Manager()

    class Meta:
        db_table = "credit_transactions"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.transaction_type} Q{self.amount} → {self.account.client.name}"


class CreditService:
    """Service layer for credit account operations."""

    @staticmethod
    @transaction.atomic
    def charge(*, account: CreditAccount, amount: Decimal,
               reference_type: str = "", reference_id=None, reference_number: str = "",
               notes: str = "", user=None) -> CreditTransaction:
        """Add a charge (debit) to the credit account."""
        locked = CreditAccount.objects.select_for_update().get(pk=account.pk)
        if amount > locked.available_credit:
            raise BusinessLogicError(
                f"Crédito insuficiente: disponible Q{locked.available_credit}, solicitado Q{amount}"
            )
        locked.current_balance += amount
        locked.save(update_fields=["current_balance", "updated_at"])

        return CreditTransaction.objects.create(
            account=locked,
            transaction_type="CHARGE",
            amount=amount,
            balance_after=locked.current_balance,
            reference_type=reference_type,
            reference_id=reference_id,
            reference_number=reference_number,
            notes=notes,
            created_by=user,
            updated_by=user,
        )

    @staticmethod
    @transaction.atomic
    def payment(*, account: CreditAccount, amount: Decimal, payment_method: str,
                reference_number: str = "", notes: str = "", user=None) -> CreditTransaction:
        """
        Record a payment (credit) against the credit account.

        amount must be strictly positive. Overpayment is allowed and produces
        a negative current_balance (saldo a favor). The stored `amount`
        always matches what was actually applied; the previous code clamped
        balance to 0 but persisted the original amount, breaking reconciliation.
        """
        if amount is None or Decimal(amount) <= 0:
            raise BusinessLogicError("El monto del pago debe ser mayor que 0.")
        amount = Decimal(amount)
        locked = CreditAccount.objects.select_for_update().get(pk=account.pk)
        locked.current_balance -= amount
        locked.save(update_fields=["current_balance", "updated_at"])

        return CreditTransaction.objects.create(
            account=locked,
            transaction_type="PAYMENT",
            amount=amount,
            balance_after=locked.current_balance,
            payment_method=payment_method,
            reference_number=reference_number,
            notes=notes,
            created_by=user,
            updated_by=user,
        )

    @staticmethod
    @transaction.atomic
    def adjustment(*, account: CreditAccount, amount: Decimal, notes: str,
                   user=None) -> CreditTransaction:
        """Manual adjustment. Positive increases debt, negative decreases it.

        Notes are mandatory. Balance is NOT clamped — a negative balance is a
        valid business state (crédito a favor).
        """
        if not notes.strip():
            raise BusinessLogicError("Los ajustes de crédito requieren justificación.")
        if amount is None or Decimal(amount) == 0:
            raise BusinessLogicError("El monto del ajuste no puede ser 0.")
        amount = Decimal(amount)
        locked = CreditAccount.objects.select_for_update().get(pk=account.pk)
        locked.current_balance += amount
        locked.save(update_fields=["current_balance", "updated_at"])

        return CreditTransaction.objects.create(
            account=locked,
            transaction_type="ADJUSTMENT",
            amount=amount,
            balance_after=locked.current_balance,
            notes=notes,
            created_by=user,
            updated_by=user,
        )

    @staticmethod
    @transaction.atomic
    def reverse_charge(*, charge: "CreditTransaction", notes: str,
                       user=None) -> "CreditTransaction":
        """
        Reverse an existing CHARGE transaction by creating a linked ADJUSTMENT
        with `reverses` pointing back to the original. Prevents double-reversal.
        """
        if charge.transaction_type != "CHARGE":
            raise BusinessLogicError(
                f"S\u00f3lo se pueden reversar transacciones CHARGE (recibido: {charge.transaction_type})."
            )
        if CreditTransaction.all_objects.filter(reverses=charge).exists():
            raise BusinessLogicError("Esta transacción ya fue reversada.")
        if not notes.strip():
            raise BusinessLogicError("El reverso de crédito requiere justificación.")

        locked = CreditAccount.objects.select_for_update().get(pk=charge.account_id)
        locked.current_balance -= charge.amount
        locked.save(update_fields=["current_balance", "updated_at"])

        return CreditTransaction.objects.create(
            account=locked,
            transaction_type="ADJUSTMENT",
            amount=-charge.amount,
            balance_after=locked.current_balance,
            reference_type=charge.reference_type,
            reference_id=charge.reference_id,
            reference_number=charge.reference_number,
            notes=notes,
            reverses=charge,
            created_by=user,
            updated_by=user,
        )
