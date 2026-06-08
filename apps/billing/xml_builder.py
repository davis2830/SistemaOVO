"""XML builder for FEL Guatemala invoices."""
from xml.etree.ElementTree import Element, SubElement, tostring

from django.utils import timezone

from apps.core.exceptions import BusinessLogicError


def _require_active_billing_profile():
    """Return the active BillingProfile or raise a friendly error."""
    from .models import BillingProfile

    profile = BillingProfile.get_active()
    if profile is None:
        raise BusinessLogicError(
            "No hay un perfil de facturación (BillingProfile) activo. "
            "Configure uno en /admin/billing/billingprofile/ o vía la API "
            "antes de emitir facturas FEL."
        )
    return profile


def build_invoice_xml(invoice) -> str:
    """
    Build the FEL-compatible XML for an invoice.
    Based on SAT Guatemala FEL schema.
    """
    profile = _require_active_billing_profile()

    root = Element("GTDocumento")
    root.set("xmlns", "http://www.sat.gob.gt/dte/fel/ComprobantesElectronicos/0.2.0")
    root.set("Version", "0.1")

    # SAT section
    sat = SubElement(root, "SAT", ClaseDocumento="dte")
    dte = SubElement(sat, "DTE", ID="DatosCertificados")
    datos_emision = SubElement(dte, "DatosEmision", ID="DatosEmision")

    # General data
    datos_generales = SubElement(datos_emision, "DatosGenerales")
    datos_generales.set("CodigoMoneda", "GTQ")
    datos_generales.set("FechaHoraEmision", timezone.now().strftime("%Y-%m-%dT%H:%M:%S-06:00"))
    datos_generales.set("Tipo", invoice.document_type)

    # Emitter (company) — leído de BillingProfile activo
    emisor = SubElement(datos_emision, "Emisor")
    emisor.set("AfiliacionIVA", profile.affiliation_iva)
    emisor.set("CodigoEstablecimiento", profile.establishment_code)
    emisor.set("CorreoEmisor", profile.contact_email)
    emisor.set("NITEmisor", profile.nit)
    emisor.set("NombreComercial", profile.commercial_name)
    emisor.set("NombreEmisor", profile.legal_name)

    direccion_emisor = SubElement(emisor, "DireccionEmisor")
    SubElement(direccion_emisor, "Direccion").text = profile.address
    SubElement(direccion_emisor, "CodigoPostal").text = profile.postal_code
    SubElement(direccion_emisor, "Municipio").text = profile.municipio
    SubElement(direccion_emisor, "Departamento").text = profile.departamento
    SubElement(direccion_emisor, "Pais").text = profile.country

    # Receiver (client)
    receptor = SubElement(datos_emision, "Receptor")
    receptor.set("CorreoReceptor", invoice.client.email or "")
    receptor.set("IDReceptor", invoice.client.nit)
    receptor.set("NombreReceptor", invoice.client.name)

    direccion_receptor = SubElement(receptor, "DireccionReceptor")
    SubElement(direccion_receptor, "Direccion").text = invoice.client.address or "Ciudad"
    SubElement(direccion_receptor, "CodigoPostal").text = "01001"
    SubElement(direccion_receptor, "Municipio").text = "GUATEMALA"
    SubElement(direccion_receptor, "Departamento").text = "GUATEMALA"
    SubElement(direccion_receptor, "Pais").text = "GT"

    # Items
    items_el = SubElement(datos_emision, "Items")
    for idx, item in enumerate(invoice.items.select_related("product").all(), 1):
        item_el = SubElement(items_el, "Item", NumeroLinea=str(idx), BienOServicio="B")
        SubElement(item_el, "Cantidad").text = str(item.display_qty)
        SubElement(item_el, "UnidadMedida").text = item.display_unit
        SubElement(item_el, "Descripcion").text = item.description
        SubElement(item_el, "PrecioUnitario").text = str(item.unit_price)
        SubElement(item_el, "Precio").text = str(item.subtotal + item.discount)
        SubElement(item_el, "Descuento").text = str(item.discount)
        SubElement(item_el, "Total").text = str(item.subtotal)

    # Totals
    totales = SubElement(datos_emision, "Totales")
    gran_total = SubElement(totales, "GranTotal")
    gran_total.text = str(invoice.total)

    return tostring(root, encoding="unicode", xml_declaration=True)
