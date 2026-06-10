"""FelGateway provider — HTTP client to the fel-gateway microservice.

The fel-gateway is a multi-tenant FEL microservice that lives alongside
SistemaOVO on the same VM. It hides the certificador (FELplex, INFILE,
Digifact, ...) behind a neutral JSON API and handles retries and
Celery-based async certification on its own.

This provider:

1. Builds a neutral invoice payload from the in-memory ``Invoice``
   snapshot — never re-reading the DB so the data stays consistent with
   the lock held by ``certify_invoice``.
2. ``POST /v1/invoices`` to enqueue the certification.
3. Polls ``GET /v1/invoices/{id}`` until a terminal status
   (``CERTIFIED`` / ``REJECTED`` / ``ANNULLED``) is reached or
   ``poll_timeout`` is exceeded.
4. Maps the gateway response back to ``FELCertificationResult``.

Cancellations are routed via the gateway's own invoice ``id`` (stored
on ``Invoice.fel_gateway_invoice_id`` during certify) — the SAT UUID
is not addressable on the gateway's REST API.

``provider_config`` shape on ``BillingProfile``:

    {
        "base_url": "http://localhost:8001",      # required
        "api_key":  "flg_xxxxxxxxxxxxxxxxxxxxxx", # required
        "timeout":  30,                           # optional, seconds
        "poll_interval": 1.0,                     # optional, seconds
        "poll_attempts": 30,                      # optional
        "tasa_iva": "0.12"                        # optional
    }
"""
from __future__ import annotations

import json
import logging
import time
import urllib.error
import urllib.request
from decimal import Decimal
from typing import Any

from .base import FELCancellationResult, FELCertificationResult, FELProvider

logger = logging.getLogger(__name__)

DEFAULT_TIMEOUT = 30
DEFAULT_POLL_INTERVAL = 1.0
DEFAULT_POLL_ATTEMPTS = 30
DEFAULT_TASA_IVA = Decimal("0.12")

TERMINAL_STATUSES = {"CERTIFIED", "REJECTED", "ANNULLED"}


class FelGatewayConfigError(ValueError):
    """Raised when ``provider_config`` is missing required fields."""


class FelGatewayProvider(FELProvider):
    """Calls the fel-gateway microservice via REST."""

    def __init__(self, config: dict[str, Any]) -> None:
        base_url = (config or {}).get("base_url")
        api_key = (config or {}).get("api_key")
        if not base_url or not api_key:
            raise FelGatewayConfigError(
                "FelGatewayProvider requiere 'base_url' y 'api_key' en "
                "BillingProfile.fel_provider_config."
            )
        self.base_url: str = str(base_url).rstrip("/")
        self.api_key: str = str(api_key)
        self.timeout: float = float(config.get("timeout", DEFAULT_TIMEOUT))
        self.poll_interval: float = float(
            config.get("poll_interval", DEFAULT_POLL_INTERVAL)
        )
        self.poll_attempts: int = int(
            config.get("poll_attempts", DEFAULT_POLL_ATTEMPTS)
        )
        tasa_iva = config.get("tasa_iva", DEFAULT_TASA_IVA)
        self.tasa_iva: Decimal = Decimal(str(tasa_iva))

    @property
    def provider_name(self) -> str:
        return "FELGATEWAY"

    # ------------------------------------------------------------------ #
    # FELProvider interface                                              #
    # ------------------------------------------------------------------ #

    def certify(self, *, invoice, xml: str = "") -> FELCertificationResult:
        try:
            payload = self._build_payload(invoice)
        except (KeyError, AttributeError, ValueError) as exc:
            logger.exception("FelGateway: error armando payload para %s", invoice.pk)
            return FELCertificationResult(
                success=False,
                error_message=f"Error armando payload: {exc}",
            )

        try:
            queued = self._post(
                "/v1/invoices",
                payload,
                expected_status=(200, 201, 202),
            )
        except _HttpError as exc:
            return FELCertificationResult(
                success=False,
                error_message=f"FelGateway POST falló: {exc}",
                raw_response=exc.body,
            )

        gateway_invoice_id = queued.get("id", "")
        status = queued.get("status", "PENDING")

        # If the gateway returned a terminal status synchronously (e.g.
        # ``?sync=true`` or an immediate idempotent hit), don't bother
        # polling — map and return.
        if status in TERMINAL_STATUSES:
            return self._map_response(queued, gateway_invoice_id)

        # Otherwise poll until terminal or timeout.
        final = self._poll_until_terminal(gateway_invoice_id)
        if final is None:
            return FELCertificationResult(
                success=False,
                error_message=(
                    f"FelGateway: la certificación no terminó en "
                    f"{self.poll_attempts * self.poll_interval:.0f}s. "
                    f"invoice_id={gateway_invoice_id}"
                ),
                provider_invoice_id=gateway_invoice_id,
            )
        return self._map_response(final, gateway_invoice_id)

    def cancel(self, *, invoice, reason: str) -> FELCancellationResult:
        gateway_id = getattr(invoice, "fel_gateway_invoice_id", "")
        if not gateway_id:
            return FELCancellationResult(
                success=False,
                error_message=(
                    "FelGateway: la factura no tiene fel_gateway_invoice_id; "
                    "no se puede anular sin el id interno del gateway."
                ),
            )

        try:
            resp = self._post(
                f"/v1/invoices/{gateway_id}/annul",
                {"motivo": reason},
                expected_status=(200, 202),
            )
        except _HttpError as exc:
            return FELCancellationResult(
                success=False,
                error_message=f"FelGateway annul falló: {exc}",
                raw_response=exc.body,
            )

        # Annul is async on the gateway: the POST response usually still
        # reads ``CERTIFIED`` because the Celery task runs after the
        # request returns. We must poll specifically for ``ANNULLED``
        # (or a failure status that isn't ``CERTIFIED``).
        if resp.get("status") != "ANNULLED":
            final = self._poll_for_status(
                gateway_id, target={"ANNULLED", "REJECTED"}
            )
            if final is None:
                return FELCancellationResult(
                    success=False,
                    error_message="FelGateway: anulación no terminó dentro del timeout.",
                )
            resp = final

        if resp.get("status") == "ANNULLED":
            return FELCancellationResult(
                success=True,
                cancel_uuid=resp.get("uuid_sat") or "",
                raw_response=json.dumps(resp)[:1000],
            )
        return FELCancellationResult(
            success=False,
            error_message=resp.get("error_message") or "Anulación no aplicada.",
            raw_response=json.dumps(resp)[:1000],
        )

    def check_status(self, *, invoice) -> dict:
        gateway_id = getattr(invoice, "fel_gateway_invoice_id", "")
        if not gateway_id:
            return {"status": invoice.status, "uuid": invoice.fel_uuid}
        try:
            return self._get(f"/v1/invoices/{gateway_id}")
        except _HttpError as exc:
            return {
                "status": "UNKNOWN",
                "uuid": invoice.fel_uuid,
                "error": str(exc),
            }

    # ------------------------------------------------------------------ #
    # Internals                                                          #
    # ------------------------------------------------------------------ #

    def _build_payload(self, invoice) -> dict[str, Any]:
        """Translate a SistemaOVO ``Invoice`` into fel-gateway's neutral schema."""
        client = invoice.client
        nit = (getattr(client, "nit", "") or "").strip().upper() or "CF"
        receptor: dict[str, Any] = {
            "nit": nit,
            "nombre": client.name,
            "direccion": getattr(client, "address", "") or "Ciudad",
        }
        if email := getattr(client, "email", ""):
            receptor["email"] = email

        items_payload: list[dict[str, Any]] = []
        for item in invoice.items.select_related("product").all():
            items_payload.append({
                "descripcion": str(item.description)[:200],
                "cantidad": str(item.display_qty),
                "precio_unitario": str(item.unit_price),
                "descuento": str(item.discount),
                "bien_o_servicio": "B",
            })

        total = Decimal(str(invoice.total))
        tasa = self.tasa_iva
        monto_iva = (total * tasa / (Decimal("1") + tasa)).quantize(Decimal("0.01"))

        # ``invoice_date`` is a ``date``; FELplex wants ISO datetime.
        fecha_iso = f"{invoice.invoice_date.isoformat()}T00:00:00"

        payload: dict[str, Any] = {
            "tipo": invoice.document_type or "FACT",
            "fecha_emision": fecha_iso,
            "moneda": "GTQ",
            "iva_incluido": True,
            "tasa_iva": str(tasa),
            "external_ref": invoice.invoice_number,
            "receptor": receptor,
            "items": items_payload,
            "totales": {
                "monto_iva": str(monto_iva),
                "total": str(total),
            },
        }
        return payload

    def _map_response(self, data: dict, gateway_invoice_id: str) -> FELCertificationResult:
        status = data.get("status")
        if status == "CERTIFIED":
            return FELCertificationResult(
                success=True,
                uuid=data.get("uuid_sat", ""),
                series=data.get("serie", ""),
                number=data.get("numero_autorizacion", ""),
                signed_xml="",  # gateway keeps the signed XML
                raw_response=json.dumps(data)[:1000],
                provider_invoice_id=gateway_invoice_id,
            )
        return FELCertificationResult(
            success=False,
            error_message=data.get("error_message") or f"Estado del gateway: {status}",
            raw_response=json.dumps(data)[:1000],
            provider_invoice_id=gateway_invoice_id,
        )

    def _poll_until_terminal(self, gateway_invoice_id: str) -> dict | None:
        return self._poll_for_status(gateway_invoice_id, target=TERMINAL_STATUSES)

    def _poll_for_status(
        self, gateway_invoice_id: str, *, target: set[str]
    ) -> dict | None:
        """Poll ``GET /v1/invoices/{id}`` until ``status`` is in ``target``.

        Returns the response dict, or ``None`` on timeout. ``target`` lets
        callers distinguish between "wait for terminal" (certify) and
        "wait for ANNULLED" (cancel), since CERTIFIED is itself terminal
        but is the starting state during an annul.
        """
        path = f"/v1/invoices/{gateway_invoice_id}"
        for attempt in range(self.poll_attempts):
            time.sleep(self.poll_interval)
            try:
                data = self._get(path)
            except _HttpError as exc:
                logger.warning(
                    "FelGateway poll attempt %s/%s failed: %s",
                    attempt + 1, self.poll_attempts, exc,
                )
                continue
            if data.get("status") in target:
                return data
        return None

    # ------------------------------------------------------------------ #
    # Low-level HTTP                                                     #
    # ------------------------------------------------------------------ #

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

    def _post(
        self,
        path: str,
        body: dict,
        *,
        expected_status: tuple[int, ...] = (200, 201, 202),
    ) -> dict:
        url = f"{self.base_url}{path}"
        data = json.dumps(body).encode("utf-8")
        req = urllib.request.Request(
            url=url, data=data, method="POST", headers=self._headers()
        )
        return self._send(req, expected_status)

    def _get(self, path: str) -> dict:
        url = f"{self.base_url}{path}"
        req = urllib.request.Request(url=url, method="GET", headers=self._headers())
        return self._send(req, expected_status=(200,))

    def _send(
        self,
        req: urllib.request.Request,
        expected_status: tuple[int, ...],
    ) -> dict:
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                body_bytes = resp.read()
                status_code = resp.status
        except urllib.error.HTTPError as exc:
            body_bytes = exc.read() if hasattr(exc, "read") else b""
            raise _HttpError(
                f"HTTP {exc.code}",
                body=body_bytes.decode("utf-8", errors="replace"),
            ) from exc
        except urllib.error.URLError as exc:
            raise _HttpError(f"Network error: {exc.reason}", body="") from exc

        text = body_bytes.decode("utf-8", errors="replace")
        if status_code not in expected_status:
            raise _HttpError(
                f"HTTP {status_code} (esperado {expected_status})",
                body=text,
            )
        try:
            return json.loads(text) if text else {}
        except json.JSONDecodeError as exc:
            raise _HttpError(
                f"Respuesta no es JSON válido: {exc}", body=text[:500]
            ) from exc


class _HttpError(RuntimeError):
    """Internal HTTP error carrying the response body for diagnostics."""

    def __init__(self, message: str, body: str = "") -> None:
        super().__init__(message)
        self.body = body
