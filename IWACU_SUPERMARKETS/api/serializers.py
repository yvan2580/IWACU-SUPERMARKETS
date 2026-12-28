from rest_framework import serializers
from accounts.models import User
from supermarkets.models import Supermarket, Branch
from catalog.models import ProductCategory, Brand, Product, ProductVariant, BranchListing
from marketplace.models import ShoppingCart, CartItem, MarketplaceCheckout, Order, OrderItem, OrderAddress, OrderStatusHistory
from customers.models import CustomerAddress, CustomerProfile
from django.contrib.auth.password_validation import validate_password


class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ["id", "email", "first_name", "last_name", "phone_number"]
        read_only_fields = fields


class RegisterSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, min_length=10)
    class Meta:
        model = User
        fields = ["email", "password", "first_name", "last_name", "phone_number"]
    def validate_password(self, value):
        validate_password(value)
        return value

    def create(self, validated_data):
        user = User.objects.create_user(**validated_data)
        CustomerProfile.objects.get_or_create(user=user)
        return user


class ProductCategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = ProductCategory
        fields = ["id", "parent", "name", "slug", "description", "image_url", "display_order"]


class BrandSerializer(serializers.ModelSerializer):
    class Meta:
        model = Brand
        fields = ["id", "name", "slug", "description", "website", "logo_url"]


class ProductVariantSerializer(serializers.ModelSerializer):
    product_name = serializers.CharField(source="product.name", read_only=True)
    unit_abbreviation = serializers.CharField(source="unit.abbreviation", read_only=True)
    class Meta:
        model = ProductVariant
        fields = ["id", "product", "product_name", "variant_name", "barcode", "manufacturer_sku", "package_quantity", "net_weight", "unit", "unit_abbreviation", "attributes"]


class ProductSerializer(serializers.ModelSerializer):
    category_name = serializers.CharField(source="category.name", read_only=True)
    brand_name = serializers.CharField(source="brand.name", read_only=True)
    variants = ProductVariantSerializer(many=True, read_only=True)
    class Meta:
        model = Product
        fields = ["id", "category", "category_name", "brand", "brand_name", "name", "slug", "description", "status", "variants"]


class BranchListingSerializer(serializers.ModelSerializer):
    product_name = serializers.CharField(source="tenant_product.variant.product.name", read_only=True)
    variant_name = serializers.CharField(source="tenant_product.variant.variant_name", read_only=True)
    supermarket_name = serializers.CharField(source="tenant_product.supermarket.business_name", read_only=True)
    branch_name = serializers.CharField(source="branch.branch_name", read_only=True)
    class Meta:
        model = BranchListing
        fields = ["id", "product_name", "variant_name", "supermarket_name", "branch", "branch_name", "selling_price", "currency", "online_available", "is_active"]


class CartItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = CartItem
        fields = ["id", "listing", "quantity"]


class ShoppingCartSerializer(serializers.ModelSerializer):
    items = CartItemSerializer(many=True, read_only=True)
    class Meta:
        model = ShoppingCart
        fields = ["id", "status", "currency", "items", "created_at"]
        read_only_fields = fields


class CustomerAddressSerializer(serializers.ModelSerializer):
    class Meta:
        model = CustomerAddress
        exclude = ["user", "created_at", "updated_at"]
        read_only_fields = ["id"]


class OrderItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = OrderItem
        fields = ["id", "product_name_snapshot", "variant_name_snapshot", "quantity", "unit_price", "discount_amount", "tax_amount", "line_total"]


class OrderAddressSerializer(serializers.ModelSerializer):
    class Meta:
        model = OrderAddress
        fields = ["id", "address_type", "recipient_name", "phone_number", "country", "province", "district", "sector", "cell", "village", "street_address", "instructions"]
        read_only_fields = fields


class OrderStatusHistorySerializer(serializers.ModelSerializer):
    class Meta:
        model = OrderStatusHistory
        fields = ["id", "old_status", "new_status", "note", "created_at"]
        read_only_fields = fields


class OrderSerializer(serializers.ModelSerializer):
    items = OrderItemSerializer(many=True, read_only=True)
    addresses = OrderAddressSerializer(many=True, read_only=True)
    status_history = OrderStatusHistorySerializer(many=True, read_only=True)
    supermarket_name = serializers.CharField(source="supermarket.business_name", read_only=True)
    branch_name = serializers.CharField(source="branch.branch_name", read_only=True)
    class Meta:
        model = Order
        fields = ["id", "order_number", "supermarket_name", "branch_name", "source", "status", "currency", "subtotal", "tax_amount", "discount_amount", "delivery_fee", "total_amount", "items", "addresses", "status_history", "created_at"]
        read_only_fields = fields


class CheckoutSerializer(serializers.ModelSerializer):
    orders = OrderSerializer(many=True, read_only=True)
    class Meta:
        model = MarketplaceCheckout
        fields = ["id", "checkout_number", "status", "currency", "subtotal", "discount_amount", "delivery_amount", "tax_amount", "total_amount", "coupon_code", "orders", "created_at"]
        read_only_fields = fields


class BranchSerializer(serializers.ModelSerializer):
    class Meta:
        model = Branch
        fields = ["id", "branch_name", "branch_code", "phone_number", "email", "province", "district", "sector", "status", "is_headquarters"]
        read_only_fields = fields
