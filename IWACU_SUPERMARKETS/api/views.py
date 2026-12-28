from decimal import Decimal, InvalidOperation

from django.contrib.auth import authenticate
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError
from rest_framework import generics, permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.exceptions import ValidationError as DRFValidationError

from api.models import ApiToken
from api.serializers import (
    UserSerializer, RegisterSerializer, ProductCategorySerializer,
    BrandSerializer, ProductSerializer, BranchListingSerializer,
    ShoppingCartSerializer, CustomerAddressSerializer, OrderSerializer,
    CheckoutSerializer, BranchSerializer,
)
from catalog.models import ProductCategory, Brand, Product, BranchListing
from customers.models import CustomerAddress
from marketplace.models import ShoppingCart, CartItem, Order, OrderAddress
from marketplace.services import create_checkout_from_cart
from supermarkets.models import Supermarket, Branch, TenantMembership
from access_control.permissions import user_has_platform_permission
from api.permissions import HasPlatformPermission, HasSupermarketPermission, selected_membership


class RegisterAPIView(generics.CreateAPIView):
    serializer_class = RegisterSerializer
    permission_classes = [permissions.AllowAny]


class LoginAPIView(APIView):
    permission_classes = [permissions.AllowAny]

    def post(self, request):
        email = request.data.get("email", "").strip()
        password = request.data.get("password", "")
        user = authenticate(request, username=email, password=password)
        if not user or not user.is_active:
            return Response({"detail": "Invalid email or password."}, status=status.HTTP_400_BAD_REQUEST)
        token, raw = ApiToken.issue(user, name=request.data.get("device_name", "Frontend session"))
        return Response({"token": raw, "token_type": "Bearer", "expires_at": token.expires_at, "user": UserSerializer(user).data})


class LogoutAPIView(APIView):
    def post(self, request):
        if getattr(request, "auth", None) and isinstance(request.auth, ApiToken):
            request.auth.is_active = False
            request.auth.save(update_fields=["is_active", "updated_at"])
        return Response(status=status.HTTP_204_NO_CONTENT)


class MeAPIView(APIView):
    def get(self, request):
        memberships = TenantMembership.objects.filter(user=request.user).select_related("supermarket")
        return Response({
            "user": UserSerializer(request.user).data,
            "memberships": [{"id": str(m.pk), "supermarket_id": str(m.supermarket_id), "supermarket": m.supermarket.business_name, "status": m.status} for m in memberships],
        })


class ProductCategoryViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = ProductCategorySerializer
    permission_classes = [permissions.AllowAny]
    queryset = ProductCategory.objects.filter(is_active=True)


class BrandViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = BrandSerializer
    permission_classes = [permissions.AllowAny]
    queryset = Brand.objects.filter(is_active=True)


class ProductViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = ProductSerializer
    permission_classes = [permissions.AllowAny]
    queryset = Product.objects.filter(status=Product.Status.ACTIVE).select_related("category", "brand").prefetch_related("variants")
    search_fields = ["name", "description", "brand__name", "category__name"]


class BranchListingViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = BranchListingSerializer
    permission_classes = [permissions.AllowAny]
    queryset = BranchListing.objects.filter(
        is_active=True, online_available=True,
        tenant_product__status="active",
        tenant_product__supermarket__status=Supermarket.Status.ACTIVE,
        branch__status=Branch.Status.ACTIVE,
    ).select_related("tenant_product__variant__product", "tenant_product__supermarket", "branch")
    search_fields = ["tenant_product__variant__product__name", "tenant_product__variant__barcode", "tenant_product__seller_sku"]

    def get_queryset(self):
        queryset = super().get_queryset()
        branch_id = self.request.query_params.get("branch")
        supermarket_id = self.request.query_params.get("supermarket")
        if branch_id:
            queryset = queryset.filter(branch_id=branch_id)
        if supermarket_id:
            queryset = queryset.filter(tenant_product__supermarket_id=supermarket_id)
        return queryset


class CartAPIView(APIView):
    def get(self, request):
        cart = ShoppingCart.objects.filter(user=request.user, status=ShoppingCart.Status.ACTIVE).first()
        if not cart:
            cart = ShoppingCart.objects.create(user=request.user)
        return Response(ShoppingCartSerializer(cart).data)

    def post(self, request):
        listing_id = request.data.get("listing")
        quantity = request.data.get("quantity", 1)
        try:
            quantity = Decimal(str(quantity))
            if quantity <= 0:
                raise ValidationError("Quantity must be greater than zero.")
            listing = BranchListing.objects.select_related(
                "branch", "tenant_product__supermarket"
            ).get(
                pk=listing_id,
                is_active=True,
                online_available=True,
                tenant_product__status="active",
                tenant_product__supermarket__status=Supermarket.Status.ACTIVE,
                branch__status=Branch.Status.ACTIVE,
            )
            cart, _ = ShoppingCart.objects.get_or_create(user=request.user, status=ShoppingCart.Status.ACTIVE)
            item, created = CartItem.objects.get_or_create(
                cart=cart, listing=listing, defaults={"quantity": quantity}
            )
            if not created:
                item.quantity += quantity
            item.full_clean()
            item.save()
            return Response(ShoppingCartSerializer(cart).data, status=status.HTTP_201_CREATED)
        except (BranchListing.DoesNotExist, ValidationError, ValueError, TypeError, InvalidOperation) as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)


class CartItemAPIView(APIView):
    def patch(self, request, item_id):
        try:
            item = CartItem.objects.get(pk=item_id, cart__user=request.user, cart__status=ShoppingCart.Status.ACTIVE)
            item.quantity = request.data.get("quantity")
            item.full_clean()
            item.save(update_fields=["quantity", "updated_at"])
            return Response(ShoppingCartSerializer(item.cart).data)
        except (CartItem.DoesNotExist, ValidationError, TypeError, ValueError) as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

    def delete(self, request, item_id):
        try:
            item = CartItem.objects.get(pk=item_id, cart__user=request.user, cart__status=ShoppingCart.Status.ACTIVE)
            cart = item.cart
            item.delete()
            return Response(ShoppingCartSerializer(cart).data)
        except CartItem.DoesNotExist:
            return Response({"detail": "Cart item not found."}, status=status.HTTP_404_NOT_FOUND)


class CheckoutAPIView(APIView):
    def post(self, request):
        cart = ShoppingCart.objects.filter(user=request.user, status=ShoppingCart.Status.ACTIVE).first()
        if not cart:
            return Response({"detail": "No active cart."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            checkout = create_checkout_from_cart(
                customer=request.user, cart=cart,
                idempotency_key=request.headers.get("Idempotency-Key", ""),
                customer_note=request.data.get("customer_note", ""),
                coupon_code=request.data.get("coupon_code", ""),
            )
            # Attach the selected address, or the customer's default delivery
            # address, to each supermarket order generated by the combined checkout.
            address_id = request.data.get("address")
            address = CustomerAddress.objects.filter(user=request.user, pk=address_id).first() if address_id else None
            if address is None:
                address = CustomerAddress.objects.filter(user=request.user, is_default=True).first()
            if address is not None:
                for order in checkout.orders.all():
                    OrderAddress.objects.update_or_create(
                        order=order,
                        address_type=OrderAddress.AddressType.DELIVERY,
                        defaults={
                            "recipient_name": address.recipient_name,
                            "phone_number": address.phone_number,
                            "country": address.country,
                            "province": address.province,
                            "district": address.district,
                            "sector": address.sector,
                            "cell": address.cell,
                            "village": address.village,
                            "street_address": address.street_address,
                            "instructions": address.delivery_instructions,
                        },
                    )
            checkout.refresh_from_db()
            return Response(CheckoutSerializer(checkout).data, status=status.HTTP_201_CREATED)
        except (ValidationError, PermissionDenied, IntegrityError) as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)


class MyOrdersAPIView(generics.ListAPIView):
    serializer_class = OrderSerializer

    def get_queryset(self):
        return Order.objects.filter(customer=self.request.user).select_related("supermarket", "branch").prefetch_related("items")


class MyAddressViewSet(viewsets.ModelViewSet):
    serializer_class = CustomerAddressSerializer

    def get_queryset(self):
        return CustomerAddress.objects.filter(user=self.request.user)

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)


class SupermarketBranchViewSet(viewsets.ReadOnlyModelViewSet):
    permission_classes = [permissions.IsAuthenticated, HasSupermarketPermission]
    required_supermarket_permission = "branches.view"
    serializer_class = BranchSerializer

    def get_queryset(self):
        membership = selected_membership(self.request)
        if not membership:
            return Branch.objects.none()
        return Branch.objects.filter(supermarket=membership.supermarket)

    def list(self, request, *args, **kwargs):
        qs = self.filter_queryset(self.get_queryset())
        return Response([{"id": str(x.pk), "branch_name": x.branch_name, "branch_code": x.branch_code, "status": x.status} for x in qs])


class PlatformSupermarketListAPIView(generics.ListAPIView):
    permission_classes = [permissions.IsAuthenticated, HasPlatformPermission]
    required_platform_permission = "platform.partners.view"

    def list(self, request, *args, **kwargs):
        rows = Supermarket.objects.all().values("id", "business_name", "slug", "status", "created_at")
        return Response(list(rows))
