"""Product catalog models — products, categories, price lists."""
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models

from apps.core.models import ActiveManager, SequenceCounter, TimeStampedModel

PRODUCT_CODE_PREFIX = "PRD-"
PRODUCT_CODE_PAD = 6


class ProductCategory(TimeStampedModel):
    """Product categories (e.g. Huevo Blanco, Huevo Rojo)."""

    name = models.CharField(max_length=100, unique=True)
    description = models.TextField(null=True, blank=True)
    is_active = models.BooleanField(default=True)

    objects = ActiveManager()
    all_objects = models.Manager()

    class Meta:
        db_table = "product_categories"
        verbose_name_plural = "Product Categories"
        ordering = ["name"]

    def __str__(self):
        return self.name


class Product(TimeStampedModel):
    """
    Products with a configurable 3-tier unit hierarchy.

    The legacy codes ``UNIDAD`` / ``CARTON`` / ``CAJA`` act as abstract
    sizes (base / secondary / tertiary). Each product decides what they
    represent through ``unit_base_name``, ``unit_secondary_name`` and
    ``unit_tertiary_name`` (e.g. for eggs: "Unidad" / "Cartón" / "Caja";
    for flour: "Kg" / "Bolsa 25kg" / "Saco 50kg"; for milk: "Litro" /
    "Galón" / "Tambo"). Products that only use 1 or 2 tiers set
    ``enable_secondary_unit`` / ``enable_tertiary_unit`` to False.

    Conversion factors stay configurable via ``units_per_secondary`` and
    ``secondary_per_tertiary``. All inventory and order quantities are
    still stored in base units; only the display labels change.
    """

    UNIT_CHOICES = [
        ("UNIDAD", "Unidad base"),
        ("CARTON", "Unidad secundaria"),
        ("CAJA", "Unidad terciaria"),
    ]

    UNIT_KIND_CHOICES = [
        ("EGGS", "Huevos"),
        ("WEIGHT", "Peso"),
        ("VOLUME", "Volumen"),
        ("PIECE", "Pieza"),
        ("OTHER", "Otro"),
    ]

    code = models.CharField(
        max_length=20, unique=True, db_index=True, blank=True,
        help_text=f"Generado autom\u00e1ticamente como {PRODUCT_CODE_PREFIX}NNNNNN si se deja vac\u00edo.",
    )
    name = models.CharField(max_length=120)
    category = models.ForeignKey(
        ProductCategory,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="products",
    )
    base_unit = models.CharField(max_length=20, choices=UNIT_CHOICES, default="UNIDAD")
    unit_kind = models.CharField(
        max_length=10, choices=UNIT_KIND_CHOICES, default="EGGS",
        help_text="Tipo de unidad del producto (huevos, peso, volumen, etc.).",
    )
    unit_base_name = models.CharField(
        max_length=40, default="Unidad",
        help_text="Etiqueta visible para la unidad base (ej. 'Unidad', 'Kg', 'Litro').",
    )
    unit_secondary_name = models.CharField(
        max_length=40, default="Cart\u00f3n", blank=True,
        help_text="Etiqueta visible para la unidad secundaria (ej. 'Cart\u00f3n', 'Bolsa').",
    )
    unit_tertiary_name = models.CharField(
        max_length=40, default="Caja", blank=True,
        help_text="Etiqueta visible para la unidad terciaria (ej. 'Caja', 'Tambo', 'Saco').",
    )
    enable_secondary_unit = models.BooleanField(
        default=True, help_text="Si el producto se vende en presentaci\u00f3n secundaria.",
    )
    enable_tertiary_unit = models.BooleanField(
        default=True, help_text="Si el producto se vende en presentaci\u00f3n terciaria.",
    )
    units_per_carton = models.PositiveIntegerField(
        default=30,
        validators=[MinValueValidator(1)],
        help_text="Unidades base contenidas en una unidad secundaria.",
    )
    cartons_per_box = models.PositiveIntegerField(
        default=24,
        validators=[MinValueValidator(1)],
        help_text="Unidades secundarias contenidas en una unidad terciaria.",
    )
    stock_minimo = models.DecimalField(
        max_digits=12, decimal_places=2, default=Decimal("0"),
        validators=[MinValueValidator(Decimal("0"))],
        help_text="Stock m\u00ednimo en unidades base para alertas de reposici\u00f3n.",
    )
    is_perishable = models.BooleanField(
        default=False, db_index=True,
        help_text="Si es True, las compras exigen fecha de vencimiento.",
    )
    vida_util_dias = models.PositiveIntegerField(
        null=True, blank=True,
        help_text="Vida \u00fatil sugerida en d\u00edas. Usado para pre-rellenar el vencimiento en compras.",
    )
    precio_venta_sugerido = models.DecimalField(
        max_digits=12, decimal_places=4, default=Decimal("0"),
        validators=[MinValueValidator(Decimal("0"))],
        help_text="Precio de venta sugerido por unidad base (referencia, no obligatorio).",
    )
    is_active = models.BooleanField(default=True, db_index=True)

    objects = ActiveManager()
    all_objects = models.Manager()

    class Meta:
        db_table = "products"
        ordering = ["code"]

    def __str__(self):
        return f"{self.code} \u2014 {self.name}"

    def clean(self):
        super().clean()
        if self.is_perishable and self.vida_util_dias in (None, 0):
            raise ValidationError({
                "vida_util_dias": "Producto perecedero requiere vida \u00fatil en d\u00edas.",
            })

    def save(self, *args, **kwargs):
        if not self.code:
            self.code = self._next_auto_code()
        super().save(*args, **kwargs)

    @classmethod
    def _next_auto_code(cls) -> str:
        seq = SequenceCounter.next(PRODUCT_CODE_PREFIX)
        return f"{PRODUCT_CODE_PREFIX}{seq:0{PRODUCT_CODE_PAD}d}"

    @property
    def units_per_box(self) -> int:
        """Total base units in a tertiary package."""
        return self.units_per_carton * self.cartons_per_box

    def get_unit_label(self, unit_code: str) -> str:
        """Return the product-specific label for a unit code (UNIDAD/CARTON/CAJA)."""
        if unit_code == "UNIDAD":
            return self.unit_base_name
        if unit_code == "CARTON":
            return self.unit_secondary_name
        if unit_code == "CAJA":
            return self.unit_tertiary_name
        raise ValueError(f"Unidad desconocida: {unit_code}")

    def _ensure_unit_enabled(self, unit_code: str) -> None:
        if unit_code == "CARTON" and not self.enable_secondary_unit:
            raise ValueError(
                f"Producto {self.code} no admite presentaci\u00f3n secundaria ({self.unit_secondary_name})."
            )
        if unit_code == "CAJA" and not self.enable_tertiary_unit:
            raise ValueError(
                f"Producto {self.code} no admite presentaci\u00f3n terciaria ({self.unit_tertiary_name})."
            )

    def convert_to_base_units(self, quantity, unit: str) -> Decimal:
        """Convert a quantity in the given unit to base units. Returns Decimal."""
        self._ensure_unit_enabled(unit)
        qty = Decimal(quantity)
        if unit == "UNIDAD":
            return qty
        if unit == "CARTON":
            return qty * Decimal(self.units_per_carton)
        if unit == "CAJA":
            return qty * Decimal(self.units_per_box)
        raise ValueError(f"Unidad desconocida: {unit}")

    def convert_from_base_units(self, base_qty, target_unit: str) -> Decimal:
        """Convert base units to the target unit. Returns Decimal."""
        self._ensure_unit_enabled(target_unit)
        qty = Decimal(base_qty)
        if target_unit == "UNIDAD":
            return qty
        if target_unit == "CARTON":
            return qty / Decimal(self.units_per_carton)
        if target_unit == "CAJA":
            return qty / Decimal(self.units_per_box)
        raise ValueError(f"Unidad desconocida: {target_unit}")


class PriceList(TimeStampedModel):
    """Named price lists (e.g. Mayorista, Minorista, Especial)."""

    name = models.CharField(max_length=100, unique=True)
    description = models.TextField(null=True, blank=True)
    is_active = models.BooleanField(default=True)

    objects = ActiveManager()
    all_objects = models.Manager()

    class Meta:
        db_table = "price_lists"
        ordering = ["name"]

    def __str__(self):
        return self.name


class PriceListItem(TimeStampedModel):
    """Price per product per unit within a price list, with validity dates."""

    UNIT_CHOICES = Product.UNIT_CHOICES

    price_list = models.ForeignKey(
        PriceList,
        on_delete=models.CASCADE,
        related_name="items",
        db_index=True,
    )
    product = models.ForeignKey(
        Product,
        on_delete=models.PROTECT,
        related_name="price_items",
    )
    unit = models.CharField(max_length=20, choices=UNIT_CHOICES)
    price = models.DecimalField(max_digits=12, decimal_places=4, help_text="Price in GTQ.")
    valid_from = models.DateField()
    valid_to = models.DateField(null=True, blank=True, help_text="Null = no expiration.")

    objects = ActiveManager()
    all_objects = models.Manager()

    class Meta:
        db_table = "price_list_items"
        unique_together = ("price_list", "product", "unit", "valid_from")
        ordering = ["price_list", "product", "valid_from"]

    def __str__(self):
        return f"{self.price_list.name} | {self.product.code} ({self.unit}) = Q{self.price}"
