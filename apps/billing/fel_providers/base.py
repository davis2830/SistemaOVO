"""FEL Provider interface — adapter pattern for multiple certificadores."""
from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass
class FELCertificationResult:
    """Result of a FEL certification attempt."""
    success: bool
    uuid: str = ""
    series: str = ""
    number: str = ""
    signed_xml: str = ""
    error_message: str = ""
    raw_response: str = ""
    # Identifier assigned by the provider's own backend (e.g. fel-gateway
    # microservice UUID). Persisted on the ``Invoice`` so cancellations
    # can be routed back to the same record without searching by SAT UUID.
    provider_invoice_id: str = ""


@dataclass
class FELCancellationResult:
    """Result of a FEL cancellation attempt."""
    success: bool
    cancel_uuid: str = ""
    error_message: str = ""
    raw_response: str = ""


class FELProvider(ABC):
    """
    Abstract base for FEL certification providers.

    Two flavours of provider exist:

    1. **XML-native providers** (Infile, G4S, MegaPrint, ...): consume the
       pre-built SAT XML directly. They use the ``xml`` argument and
       ignore ``invoice`` other than for logging.
    2. **JSON gateway providers** (fel-gateway): build their own payload
       from the ``invoice`` snapshot. They ignore ``xml``.

    Both arguments are keyword-only so we can keep adding context later
    (e.g. ``tenant``, ``correlation_id``) without breaking implementations.
    """

    @property
    @abstractmethod
    def provider_name(self) -> str:
        """Name of the provider (e.g. 'INFILE', 'DIGIFACT')."""

    @abstractmethod
    def certify(self, *, invoice, xml: str = "") -> FELCertificationResult:
        """Certify ``invoice`` with the underlying certificador.

        ``xml`` is the pre-built SAT XML, snapshotted under the same lock
        that produced the in-memory ``invoice``. XML-native providers
        consume it directly; JSON gateways may discard it.
        """

    @abstractmethod
    def cancel(self, *, invoice, reason: str) -> FELCancellationResult:
        """Annul a previously certified ``invoice``.

        Providers should prefer ``invoice.fel_gateway_invoice_id`` (set
        on certify) over ``invoice.fel_uuid`` when both are available,
        since gateways often address records by their internal id.
        """

    @abstractmethod
    def check_status(self, *, invoice) -> dict:
        """Lookup the current status of a certified document.

        Default implementations may return a minimal snapshot built from
        local state; remote providers can override to query their API.
        """
