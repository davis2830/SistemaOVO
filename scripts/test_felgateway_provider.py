"""Smoke test for FelGatewayProvider against a local fel-gateway instance.

Pre-req: ``docker compose up`` on fel-gateway running at ``http://localhost:8001``
plus a tenant whose API key is exported as ``FEL_GATEWAY_API_KEY``.

Usage::

    cd /home/ubuntu/repos/SistemaOVO
    . .venv/bin/activate
    export DJANGO_SETTINGS_MODULE=sistemaovo.settings
    export FEL_GATEWAY_API_KEY=flg_xxxxxxxxxxxxxxxxxx
    python scripts/test_felgateway_provider.py

The script does NOT need Django's DB — it builds a stub ``Invoice`` /
``Client`` / ``InvoiceItem`` in memory that mimics the model interface.
This isolates the provider from the rest of SistemaOVO while still
covering the real network call to the gateway and FELplex.
"""
from __future__ import annotations

import os
import sys
import time
import uuid
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Iterable

# Make ``apps`` importable without booting Django, then load the provider.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
# The provider only touches the stdlib + dataclasses from .base, so we
# can import it without Django being configured.
from apps.billing.fel_providers.felgateway_provider import (  # noqa: E402
    FelGatewayProvider,
)


@dataclass
class FakeClient:
    name: str = "Consumidor Final"
    nit: str = "CF"
    address: str = "Ciudad"
    email: str = ""


@dataclass
class FakeProduct:
    code: str = "PRD-000001"
    name: str = "Carton huevos 30u"


@dataclass
class FakeItem:
    description: str
    display_unit: str
    display_qty: Decimal
    unit_price: Decimal
    discount: Decimal
    product: FakeProduct = field(default_factory=FakeProduct)


class FakeItemsManager:
    def __init__(self, items: Iterable[FakeItem]) -> None:
        self._items = list(items)

    def select_related(self, *_args, **_kwargs):  # noqa: D401
        """Match Django QuerySet API; the provider only iterates."""
        return self

    def all(self):
        return list(self._items)


@dataclass
class FakeInvoice:
    invoice_number: str
    invoice_date: date
    document_type: str
    total: Decimal
    client: FakeClient
    items: FakeItemsManager
    pk: str = field(default_factory=lambda: str(uuid.uuid4()))
    fel_uuid: str = ""
    fel_gateway_invoice_id: str = ""
    status: str = "DRAFT"


def _build_invoice() -> FakeInvoice:
    return FakeInvoice(
        invoice_number=f"OVO-SMK-{int(time.time())}",
        invoice_date=date.today(),
        document_type="FACT",
        total=Decimal("100.00"),
        client=FakeClient(),
        items=FakeItemsManager([
            FakeItem(
                description="Cartón huevos 30u",
                display_unit="Cartón",
                display_qty=Decimal("2"),
                unit_price=Decimal("50.00"),
                discount=Decimal("0"),
            ),
        ]),
    )


def main() -> int:
    api_key = os.environ.get("FEL_GATEWAY_API_KEY")
    if not api_key:
        sys.stderr.write(
            "FEL_GATEWAY_API_KEY no está set. Levantá fel-gateway local, "
            "creá un tenant y exportá su api_key antes de correr esto.\n",
        )
        return 2

    provider = FelGatewayProvider(
        config={
            "base_url": os.environ.get(
                "FEL_GATEWAY_URL", "http://localhost:8001"
            ),
            "api_key": api_key,
            "poll_interval": 0.5,
            "poll_attempts": 60,
            "timeout": 30,
        }
    )

    # ----------------------------- certify ----------------------------- #
    invoice = _build_invoice()
    print(f"[certify] external_ref={invoice.invoice_number}")
    result = provider.certify(invoice=invoice)
    print(f"[certify] success={result.success}")
    print(f"[certify] uuid={result.uuid!r}")
    print(f"[certify] series={result.series!r} number={result.number!r}")
    print(f"[certify] provider_invoice_id={result.provider_invoice_id!r}")
    if result.error_message:
        print(f"[certify] error={result.error_message}")
    if not result.success:
        return 1

    # Persist the gateway id on the in-memory invoice (services.py does
    # this against the DB).
    invoice.fel_gateway_invoice_id = result.provider_invoice_id
    invoice.fel_uuid = result.uuid

    # ----------------------------- cancel ------------------------------ #
    print(f"\n[cancel] annulling {invoice.fel_gateway_invoice_id}")
    cancel_result = provider.cancel(invoice=invoice, reason="Smoke test")
    print(f"[cancel] success={cancel_result.success}")
    print(f"[cancel] cancel_uuid={cancel_result.cancel_uuid!r}")
    if cancel_result.error_message:
        print(f"[cancel] error={cancel_result.error_message}")
    if not cancel_result.success:
        return 1

    # ----------------------------- check_status ----------------------- #
    status = provider.check_status(invoice=invoice)
    print(f"\n[status] {status.get('status', '?')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
