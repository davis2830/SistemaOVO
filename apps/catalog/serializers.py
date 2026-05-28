"""Serializers for the catalog module."""
from rest_framework import serializers

from .models import PriceList, PriceListItem, Product, ProductCategory


class ProductCategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = ProductCategory
        fields = ("id", "name", "description", "is_active", "created_at", "updated_at")
        read_only_fields = ("id", "created_at", "updated_at")


class ProductSerializer(serializers.ModelSerializer):
    category_name = serializers.CharField(source="category.name", read_only=True, default=None)
    units_per_box = serializers.IntegerField(read_only=True)
    code = serializers.CharField(required=False, allow_blank=True)

    class Meta:
        model = Product
        fields = (
            "id",
            "code",
            "name",
            "category",
            "category_name",
            "base_unit",
            "unit_kind",
            "unit_base_name",
            "unit_secondary_name",
            "unit_tertiary_name",
            "enable_secondary_unit",
            "enable_tertiary_unit",
            "units_per_carton",
            "cartons_per_box",
            "units_per_box",
            "stock_minimo",
            "is_perishable",
            "vida_util_dias",
            "precio_venta_sugerido",
            "is_active",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "created_at", "updated_at")

    def validate(self, attrs):
        is_perishable = attrs.get(
            "is_perishable",
            getattr(self.instance, "is_perishable", False),
        )
        vida_util = attrs.get(
            "vida_util_dias",
            getattr(self.instance, "vida_util_dias", None),
        )
        if is_perishable and (vida_util in (None, 0)):
            raise serializers.ValidationError({
                "vida_util_dias": "Producto perecedero requiere vida \u00fatil en d\u00edas (> 0).",
            })
        return attrs


class PriceListSerializer(serializers.ModelSerializer):
    class Meta:
        model = PriceList
        fields = ("id", "name", "description", "is_active", "created_at", "updated_at")
        read_only_fields = ("id", "created_at", "updated_at")


class PriceListItemSerializer(serializers.ModelSerializer):
    product_code = serializers.CharField(source="product.code", read_only=True)
    product_name = serializers.CharField(source="product.name", read_only=True)
    price_list_name = serializers.CharField(source="price_list.name", read_only=True)

    class Meta:
        model = PriceListItem
        fields = (
            "id",
            "price_list",
            "price_list_name",
            "product",
            "product_code",
            "product_name",
            "unit",
            "price",
            "valid_from",
            "valid_to",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "created_at", "updated_at")
