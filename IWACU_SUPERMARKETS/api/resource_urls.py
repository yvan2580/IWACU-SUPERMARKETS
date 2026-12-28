"""Versioned routes for the remaining IWACU domain APIs."""
from decimal import Decimal
from django.urls import include, path
from django.utils import timezone
from django.db import transaction, connection
from rest_framework.routers import DefaultRouter
from rest_framework import permissions, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError as DRFValidationError
from rest_framework.response import Response
from rest_framework import status

from api.resource_views import (
    TenantModelViewSet, ReadOnlyTenantModelViewSet, PublicReadOnlyModelViewSet,
    UserOwnedModelViewSet, TenantProductViewSet, ManageBranchListingViewSet,
    StockTransferViewSet, StockAdjustmentViewSet, StockCountViewSet,
    StockTransferItemViewSet, StockAdjustmentItemViewSet, StockCountItemViewSet,
    StockMovementViewSet, StockMovementCreateAPIView, GoodsReceiptViewSet,
    RegisterSessionViewSet, POSSaleAPIView, DeliveryViewSet,
    JournalEntryViewSet, JournalPostAPIView, PartnerApplicationViewSet,
    PlatformRoleViewSet, PlatformUserRoleViewSet, SupermarketRoleViewSet, EmployeeViewSet,
    PublicBusinessViewSet, PublicBranchViewSet, PublicProductVariantViewSet,
    CustomerProfileAPIView, BusinessProfileAPIView, BusinessOverviewAPIView, PlatformOverviewAPIView,
    NotificationViewSet, NotificationPreferenceAPIView,
    SupportTicketViewSet, SupportMessageViewSet, AuditLogViewSet,
    PermissionCatalogueViewSet,
)
from api.resource_serializers import make_model_serializer
from api.models import ApiToken
from audit.services import record_audit_event
from api.resource_views import (
    HasTenantResourcePermission,
)
from rest_framework.views import APIView
from rest_framework.permissions import IsAuthenticated, AllowAny
from access_control.permissions import is_iwacu_super_admin, user_has_platform_permission
from access_control.models import AccessPermission
from access_control.services import grant_platform_permission, revoke_platform_permission
from payments.services import request_refund
from accounts.models import User
from supermarkets.models import (
    Branch, TenantMembership, Department, JobPosition, Employee,
    EmployeeBranchAssignment, Supermarket,
)
from catalog.models import (
    UnitOfMeasure, TaxCategory, TaxRate, ProductCategory, Brand, Product,
    ProductVariant, ProductAttribute, ProductAttributeValue, ProductImage,
    TenantProduct, BranchListing, PriceHistory,
)
from inventory.models import (
    InventoryLocation, StockBalance, StockMovement, StockReservation,
    StockTransfer, StockTransferItem, StockAdjustment, StockAdjustmentItem,
    StockCount, StockCountItem, ProductBatch, BatchStock,
)
from procurement.models import (
    Supplier, SupplierProduct, PurchaseOrder, PurchaseOrderItem, GoodsReceipt,
    GoodsReceiptItem, SupplierBill, SupplierBillItem, SupplierPayment,
    SupplierReturn, SupplierReturnItem,
)
from marketplace.models import (
    Order, OrderStatusHistory, OrderAddress, Coupon,
    ReturnRequest, ReturnItem, MarketplaceCheckout,
)
from sales.models import CashRegister, RegisterSession, CashMovement, SaleRecord
from payments.models import PaymentMethod, Payment, PaymentAllocation, Refund, RefundTransaction
from delivery.models import DeliveryZone, DeliveryFeeRule, DeliveryPartner, DeliveryAssignment, DeliveryEvent
from customers.models import (
    CustomerAddress, TenantCustomer, CustomerGroup, CustomerGroupMember,
    LoyaltyProgram, LoyaltyAccount, LoyaltyTransaction, Wishlist,
    WishlistItem, ProductReview,
)
from hr.models import (
    EmployeeContract, WorkShift, EmployeeShiftAssignment, AttendanceRecord,
    LeaveType, LeaveRequest, PayrollRun, PayrollComponent, PayrollItem,
    PayrollItemComponent,
)
from accounting.models import (
    AccountingEntity, ChartOfAccount, AccountingPeriod, JournalEntry, Expense,
    JournalLine, FinancialAccount, ExpenseCategory, Expense, SalesInvoice,
    FinancialTransaction, BankReconciliation, BankReconciliationItem,
)
from platform_ops.models import (
    PartnerAgreement, SubscriptionPlan, TenantSubscription, SubscriptionInvoice,
    CommissionPlan, TenantCommissionRule, CommissionEntry, PayoutAccount,
    SellerSettlement, SellerSettlementLine, Payout,
)
from communications.models import NotificationTemplate
from support.models import SupportCategory


class HealthAPIView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        try:
            connection.ensure_connection()
            database = "ok"
        except Exception:
            database = "error"
        status_code = 200 if database == "ok" else 503
        return Response({"status": "ok" if database == "ok" else "degraded", "service": "iwacu-api", "version": "v1", "database": database}, status=status_code)




class PlatformPermission(permissions.BasePermission):
    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated or not request.user.is_active:
            return False
        if is_iwacu_super_admin(request.user):
            return True
        code = view.read_permission if request.method in permissions.SAFE_METHODS else view.write_permission
        return bool(code and user_has_platform_permission(request.user, code))


class PlatformModelViewSet(viewsets.ModelViewSet):
    http_method_names = ["get", "post", "put", "patch", "head", "options"]
    model = None
    read_permission = "platform.settings.manage"
    write_permission = "platform.settings.manage"
    read_only_fields = ("id", "created_at", "updated_at")
    relation_scopes = {}
    permission_classes = [IsAuthenticated, PlatformPermission]

    def get_queryset(self):
        return self.model.objects.all()

    def get_serializer_class(self):
        return make_model_serializer(self.model, read_only=self.read_only_fields, related_scope=self.relation_scopes)

    @transaction.atomic
    def perform_create(self, serializer):
        instance = serializer.save()
        record_audit_event(
            actor=self.request.user,
            action=f"platform.{self.model._meta.model_name}.created",
            scope="platform",
            target=instance,
            details={"model": self.model._meta.label},
        )

    @transaction.atomic
    def perform_update(self, serializer):
        changed_fields = sorted(serializer.validated_data.keys())
        instance = serializer.save()
        record_audit_event(
            actor=self.request.user,
            action=f"platform.{self.model._meta.model_name}.updated",
            scope="platform",
            target=instance,
            details={"model": self.model._meta.label, "changed_fields": changed_fields},
        )


class PlatformProductReviewViewSet(viewsets.ReadOnlyModelViewSet):
    permission_classes = [IsAuthenticated, PlatformPermission]
    read_permission = "platform.catalog.manage"
    write_permission = "platform.catalog.manage"
    http_method_names = ["get", "post", "head", "options"]

    def get_queryset(self):
        return ProductReview.objects.all().select_related("user", "listing", "order_item")

    def get_serializer_class(self):
        return make_model_serializer(ProductReview, read_only=("id", "created_at", "updated_at"))

    @action(detail=True, methods=["post"])
    def approve(self, request, pk=None):
        review = self.get_object()
        review.status = ProductReview.Status.APPROVED
        review.save(update_fields=["status", "updated_at"])
        record_audit_event(actor=request.user, action="platform.catalog_review.approved", scope="platform", target=review, details={"reviewer_id": str(request.user.pk)})
        return Response(self.get_serializer(review).data)

    @action(detail=True, methods=["post"])
    def reject(self, request, pk=None):
        review = self.get_object()
        review.status = ProductReview.Status.REJECTED
        review.save(update_fields=["status", "updated_at"])
        record_audit_event(actor=request.user, action="platform.catalog_review.rejected", scope="platform", target=review, details={"reviewer_id": str(request.user.pk)})
        return Response(self.get_serializer(review).data)


class PlatformSupermarketViewSet(PlatformModelViewSet):
    http_method_names = ["get", "post", "head", "options"]
    model = Supermarket
    read_permission = "platform.partners.view"
    write_permission = "platform.partners.suspend"
    read_only_fields = ("id", "created_at", "updated_at", "business_name", "legal_name", "slug", "registration_number", "contact_email", "contact_phone", "website", "description", "default_currency", "status")

    def create(self, request, *args, **kwargs):
        raise PermissionDenied("Supermarkets are created through approved partner applications.")

    @action(detail=True, methods=["post"])
    def suspend(self, request, pk=None):
        supermarket = self.get_object()
        supermarket.status = Supermarket.Status.SUSPENDED
        supermarket.save(update_fields=["status", "updated_at"])
        from audit.services import record_audit_event
        record_audit_event(actor=request.user, action="platform.supermarket.suspended", scope="platform", target=supermarket, details={"business_name": supermarket.business_name})
        return Response(self.get_serializer(supermarket).data)

    @action(detail=True, methods=["post"])
    def reactivate(self, request, pk=None):
        supermarket = self.get_object()
        supermarket.status = Supermarket.Status.ACTIVE
        supermarket.save(update_fields=["status", "updated_at"])
        from audit.services import record_audit_event
        record_audit_event(actor=request.user, action="platform.supermarket.reactivated", scope="platform", target=supermarket, details={"business_name": supermarket.business_name})
        return Response(self.get_serializer(supermarket).data)


class PlatformPermissionGrantAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, role_id):
        if not is_iwacu_super_admin(request.user):
            raise PermissionDenied("Only the IWACU Super Admin can modify platform role permissions.")
        from access_control.models import Role
        from access_control.services import grant_platform_permission
        role = Role.objects.filter(pk=role_id, scope=Role.Scope.PLATFORM, supermarket__isnull=True).first()
        permission = AccessPermission.objects.filter(pk=request.data.get("permission"), scope=AccessPermission.Scope.PLATFORM, is_active=True).first()
        if not role or not permission:
            raise DRFValidationError("Platform role or permission was not found.")
        try:
            assignment = grant_platform_permission(request.user, role, permission)
        except Exception as exc:
            raise DRFValidationError(str(exc))
        return Response({"role": role.code, "permission": permission.code, "assignment_id": str(assignment.pk)}, status=201)

    def delete(self, request, role_id):
        if not is_iwacu_super_admin(request.user):
            raise PermissionDenied("Only the IWACU Super Admin can modify platform role permissions.")
        from access_control.models import Role
        from access_control.services import revoke_platform_permission
        role = Role.objects.filter(pk=role_id, scope=Role.Scope.PLATFORM, supermarket__isnull=True).first()
        permission = AccessPermission.objects.filter(pk=request.query_params.get("permission"), scope=AccessPermission.Scope.PLATFORM).first()
        if not role or not permission:
            raise DRFValidationError("Platform role or permission was not found.")
        try:
            revoked = revoke_platform_permission(request.user, role, permission)
        except Exception as exc:
            raise DRFValidationError(str(exc))
        return Response({"revoked": revoked})


class TenantMembershipViewSet(TenantModelViewSet):
    model = TenantMembership
    tenant_lookup = "supermarket"
    read_permission = "memberships.view"
    write_permission = "memberships.manage"
    read_only_fields = ("id", "created_at", "updated_at", "supermarket", "invited_by", "joined_at")
    relation_scopes = {"user": "is_active"}
    forced_fields = {"invited_by": "user"}


class ProductPriceHistoryViewSet(ReadOnlyTenantModelViewSet):
    model = PriceHistory
    tenant_lookup = "listing__tenant_product__supermarket"
    read_permission = "pricing.manage"


class MyOrderViewSet(viewsets.ReadOnlyModelViewSet):
    permission_classes = [IsAuthenticated]
    def get_queryset(self):
        return Order.objects.filter(customer=self.request.user).select_related("supermarket", "branch", "checkout").prefetch_related("items", "status_history", "addresses")
    def get_serializer_class(self):
        from api.serializers import OrderSerializer
        return OrderSerializer

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        order = self.get_object()
        from marketplace.services import change_order_status
        try:
            order = change_order_status(order=order, new_status=Order.Status.CANCELLED, actor=request.user, note=request.data.get("note", "Cancelled by customer."))
        except Exception as exc:
            raise DRFValidationError(str(exc))
        from api.serializers import OrderSerializer
        return Response(OrderSerializer(order).data)


class SupermarketOrderViewSet(viewsets.ReadOnlyModelViewSet):
    permission_classes = [IsAuthenticated, HasTenantResourcePermission]
    read_permission = "orders.view"
    write_permission = "orders.manage"
    def get_queryset(self):
        membership = getattr(self.request, "supermarket_membership", None)
        return Order.objects.filter(supermarket=membership.supermarket).select_related("customer", "branch").prefetch_related("items", "status_history")
    def get_serializer_class(self):
        from api.serializers import OrderSerializer
        return OrderSerializer
    @action(detail=True, methods=["post"])
    def transition(self, request, pk=None):
        order = self.get_object()
        from marketplace.services import change_order_status
        try:
            order = change_order_status(order=order, new_status=request.data.get("status"), actor=request.user, note=request.data.get("note", ""))
        except Exception as exc:
            raise DRFValidationError(str(exc))
        from api.serializers import OrderSerializer
        return Response(OrderSerializer(order).data)


class CustomerReturnViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated]
    http_method_names = ["get", "post", "head", "options"]

    def get_queryset(self):
        return ReturnRequest.objects.filter(requested_by=self.request.user).select_related("order").prefetch_related("items")

    def get_serializer_class(self):
        return make_model_serializer(ReturnRequest, read_only=("id", "created_at", "updated_at", "requested_by", "status", "reviewed_by"))

    def perform_create(self, serializer):
        order = serializer.validated_data["order"]
        if order.customer_id != self.request.user.pk:
            raise PermissionDenied("You can only request a return for your own order.")
        if order.status not in {Order.Status.DELIVERED, Order.Status.COMPLETED}:
            raise DRFValidationError("Returns can only be requested for delivered or completed orders.")
        serializer.save(requested_by=self.request.user, status=ReturnRequest.Status.REQUESTED)


class BusinessReturnRequestViewSet(viewsets.ReadOnlyModelViewSet):
    permission_classes = [IsAuthenticated, HasTenantResourcePermission]
    read_permission = "orders.view"
    write_permission = "orders.manage"

    def get_queryset(self):
        membership = getattr(self.request, "supermarket_membership", None)
        return ReturnRequest.objects.filter(order__supermarket=membership.supermarket).select_related("order", "requested_by").prefetch_related("items")

    def get_serializer_class(self):
        return make_model_serializer(ReturnRequest, read_only=("id", "created_at", "updated_at", "order", "requested_by", "reason", "status", "reviewed_by"))

    @action(detail=True, methods=["post"])
    def approve(self, request, pk=None):
        item = self.get_object()
        if item.status != ReturnRequest.Status.REQUESTED:
            raise DRFValidationError("Only requested returns can be approved.")
        item.status = ReturnRequest.Status.APPROVED
        item.reviewed_by = request.user
        item.save(update_fields=["status", "reviewed_by", "updated_at"])
        from audit.services import record_audit_event
        record_audit_event(actor=request.user, action="orders.return.approved", scope="supermarket", target=item, supermarket=item.order.supermarket, details={"order_id": str(item.order_id)})
        return Response(self.get_serializer(item).data)

    @action(detail=True, methods=["post"])
    def reject(self, request, pk=None):
        item = self.get_object()
        if item.status != ReturnRequest.Status.REQUESTED:
            raise DRFValidationError("Only requested returns can be rejected.")
        item.status = ReturnRequest.Status.REJECTED
        item.reviewed_by = request.user
        item.save(update_fields=["status", "reviewed_by", "updated_at"])
        from audit.services import record_audit_event
        record_audit_event(actor=request.user, action="orders.return.rejected", scope="supermarket", target=item, supermarket=item.order.supermarket, details={"order_id": str(item.order_id), "reason": request.data.get("reason", "")})
        return Response(self.get_serializer(item).data)


class CustomerReturnItemViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated]
    http_method_names = ["get", "post", "head", "options"]

    def get_queryset(self):
        return ReturnItem.objects.filter(return_request__requested_by=self.request.user).select_related("return_request", "order_item")

    def get_serializer_class(self):
        return make_model_serializer(ReturnItem, read_only=("id", "created_at", "updated_at"))

    def perform_create(self, serializer):
        return_request = serializer.validated_data["return_request"]
        order_item = serializer.validated_data["order_item"]
        if return_request.requested_by_id != self.request.user.pk or order_item.order_id != return_request.order_id:
            raise PermissionDenied("Return item must belong to your return request and its order.")
        already_requested = sum((row.quantity for row in ReturnItem.objects.filter(return_request__order=return_request.order, order_item=order_item)), Decimal("0"))
        if already_requested + serializer.validated_data["quantity"] > order_item.quantity:
            raise DRFValidationError("Return quantity exceeds the quantity purchased.")
        serializer.save()


class MyCheckoutViewSet(viewsets.ReadOnlyModelViewSet):
    permission_classes = [IsAuthenticated]
    def get_queryset(self):
        return MarketplaceCheckout.objects.filter(customer=self.request.user).prefetch_related("orders__items", "orders__addresses")
    def get_serializer_class(self):
        from api.serializers import CheckoutSerializer
        return CheckoutSerializer




class CustomerPaymentAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        checkout = MarketplaceCheckout.objects.filter(pk=request.data.get("checkout"), customer=request.user).first()
        method = PaymentMethod.objects.filter(pk=request.data.get("method"), is_active=True).first()
        if checkout is None or method is None:
            raise DRFValidationError("Checkout or active payment method was not found.")
        if method.supermarket_id and not checkout.orders.filter(supermarket_id=method.supermarket_id).exists():
            raise DRFValidationError("Payment method does not apply to this checkout.")
        try:
            amount = Decimal(str(request.data.get("amount", checkout.total_amount)))
        except Exception:
            raise DRFValidationError("Payment amount must be a valid decimal amount.")
        paid_total = sum(
            (row.amount for row in checkout.payments.filter(status=Payment.Status.SUCCEEDED)),
            Decimal("0.00"),
        )
        outstanding = max(Decimal("0.00"), checkout.total_amount - paid_total)
        if amount <= 0 or amount > outstanding:
            raise DRFValidationError("Payment amount must be positive and cannot exceed the checkout balance.")
        if method.supermarket_id and checkout.orders.values("supermarket_id").distinct().count() != 1:
            raise DRFValidationError("A supermarket-specific payment method cannot be used for a multi-supermarket checkout. Choose a platform-wide payment method.")
        key = request.headers.get("Idempotency-Key") or request.data.get("idempotency_key") or None
        if key:
            existing = Payment.objects.filter(idempotency_key=key).first()
            if existing:
                if existing.checkout_id != checkout.pk or existing.method_id != method.pk or existing.amount != amount:
                    raise DRFValidationError("Idempotency key was already used for a different payment request.")
                return Response(make_model_serializer(Payment, read_only=("id", "created_at", "updated_at", "provider_reference", "status", "paid_at", "metadata"))(existing).data)
        payment = Payment(checkout=checkout, method=method, amount=amount, currency=checkout.currency, status=Payment.Status.INITIATED, idempotency_key=key)
        try:
            payment.full_clean()
            payment.save()
        except Exception as exc:
            raise DRFValidationError(str(exc))
        return Response(make_model_serializer(Payment, read_only=("id", "created_at", "updated_at", "provider_reference", "status", "paid_at", "metadata"))(payment).data, status=201)


class MyPaymentViewSet(viewsets.ReadOnlyModelViewSet):
    permission_classes = [IsAuthenticated]
    def get_queryset(self):
        return Payment.objects.filter(Q(checkout__customer=self.request.user) | Q(order__customer=self.request.user)).select_related("checkout", "order", "method")
    def get_serializer_class(self):
        return make_model_serializer(Payment, read_only=("id", "created_at", "updated_at", "checkout", "order", "method", "amount", "currency", "status", "provider_reference", "idempotency_key", "paid_at", "metadata"))


class CustomerRefundAPIView(APIView):
    permission_classes = [IsAuthenticated]
    def post(self, request):
        order = Order.objects.filter(pk=request.data.get("order"), customer=request.user).first()
        if order is None:
            raise DRFValidationError("Order was not found.")
        try:
            refund = request_refund(order=order, amount=request.data.get("amount"), reason=request.data.get("reason", ""), requested_by=request.user)
        except Exception as exc:
            raise DRFValidationError(str(exc))
        return Response(make_model_serializer(Refund, read_only=("id", "created_at", "updated_at", "status", "processed_by", "processed_at"))(refund).data, status=201)


class MyRefundViewSet(viewsets.ReadOnlyModelViewSet):
    permission_classes = [IsAuthenticated]
    def get_queryset(self):
        return Refund.objects.filter(order__customer=self.request.user).select_related("order")
    def get_serializer_class(self):
        return make_model_serializer(Refund, read_only=("id", "created_at", "updated_at"))


class PlatformRefundViewSet(PlatformModelViewSet):
    http_method_names = ["get", "post", "head", "options"]
    model = Refund
    read_permission = "platform.finance.view"
    write_permission = "platform.payouts.manage"
    read_only_fields = ("id", "created_at", "updated_at", "order", "amount", "reason", "requested_by", "processed_at")
    queryset = Refund.objects.all()

    def create(self, request, *args, **kwargs):
        raise PermissionDenied("Refund records are created through customer refund requests.")

    @action(detail=True, methods=["post"])
    def approve(self, request, pk=None):
        refund = self.get_object()
        if refund.status != Refund.Status.REQUESTED:
            raise DRFValidationError("Only requested refunds can be approved.")
        refund.status = Refund.Status.APPROVED
        refund.processed_by = request.user
        refund.save(update_fields=["status", "processed_by", "updated_at"])
        return Response(self.get_serializer(refund).data)


class AvailablePaymentMethodViewSet(viewsets.ReadOnlyModelViewSet):
    permission_classes = [AllowAny]
    def get_queryset(self):
        supermarket = self.request.query_params.get("supermarket")
        qs = PaymentMethod.objects.filter(is_active=True)
        if supermarket:
            qs = qs.filter(Q(supermarket_id=supermarket) | Q(supermarket__isnull=True))
        else:
            qs = qs.filter(supermarket__isnull=True)
        return qs
    def get_serializer_class(self):
        return make_model_serializer(PaymentMethod, read_only=("id", "created_at", "updated_at", "supermarket"))


class CartCheckoutCouponView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        from marketplace.models import ShoppingCart
        from marketplace.services import calculate_coupon_discount
        code = str(request.data.get("code", "")).strip().upper()
        cart = ShoppingCart.objects.filter(user=request.user, status=ShoppingCart.Status.ACTIVE).first()
        if cart is None:
            return Response({"valid": False, "detail": "No active shopping cart."}, status=400)
        subtotal = sum(
            (item.quantity * item.listing.selling_price for item in cart.items.select_related("listing")),
            Decimal("0.00"),
        )
        try:
            coupon, discount = calculate_coupon_discount(
                customer=request.user,
                coupon_code=code,
                subtotal=subtotal,
                lock=False,
            )
        except Exception as exc:
            return Response({"valid": False, "detail": str(exc)}, status=400)
        return Response({
            "valid": True,
            "code": coupon.code,
            "discount_amount": str(discount),
            "currency": cart.currency,
            "cart_subtotal": str(subtotal),
        })


class PurchaseOrderViewSet(TenantModelViewSet):
    model = PurchaseOrder
    tenant_lookup = "supermarket"
    read_permission = "procurement.view"
    write_permission = "procurement.manage"
    read_only_fields = ("id", "created_at", "updated_at", "supermarket", "status", "requested_by", "approved_by", "subtotal", "tax_amount", "total_amount")
    relation_scopes = {"branch": "supermarket", "supplier": "supermarket"}
    forced_fields = {"requested_by": "user"}

    @action(detail=True, methods=["post"])
    def submit(self, request, pk=None):
        order = self.get_object()
        if order.status != PurchaseOrder.Status.DRAFT:
            raise DRFValidationError("Only draft purchase orders can be submitted.")
        if not order.items.exists():
            raise DRFValidationError("Add at least one item before submitting the purchase order.")
        order.status = PurchaseOrder.Status.SUBMITTED
        order.save(update_fields=["status", "updated_at"])
        from audit.services import record_audit_event
        record_audit_event(actor=request.user, action="procurement.purchase_order.submitted", scope="supermarket", target=order, supermarket=order.supermarket, details={"order_number": order.order_number})
        return Response(self.get_serializer(order).data)

    @action(detail=True, methods=["post"])
    def approve(self, request, pk=None):
        order = self.get_object()
        if order.status != PurchaseOrder.Status.SUBMITTED:
            raise DRFValidationError("Only submitted purchase orders can be approved.")
        order.status = PurchaseOrder.Status.APPROVED
        order.approved_by = request.user
        order.save(update_fields=["status", "approved_by", "updated_at"])
        from audit.services import record_audit_event
        record_audit_event(actor=request.user, action="procurement.purchase_order.approved", scope="supermarket", target=order, supermarket=order.supermarket, details={"order_number": order.order_number})
        return Response(self.get_serializer(order).data)

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        order = self.get_object()
        if order.status in {PurchaseOrder.Status.PARTIAL, PurchaseOrder.Status.RECEIVED, PurchaseOrder.Status.CANCELLED}:
            raise DRFValidationError("This purchase order can no longer be cancelled.")
        if order.items.filter(quantity_received__gt=0).exists():
            raise DRFValidationError("A purchase order with received quantities cannot be cancelled.")
        order.status = PurchaseOrder.Status.CANCELLED
        order.save(update_fields=["status", "updated_at"])
        return Response(self.get_serializer(order).data)


class PurchaseOrderItemViewSet(TenantModelViewSet):
    model = PurchaseOrderItem
    tenant_lookup = "purchase_order__supermarket"
    read_permission = "procurement.view"
    write_permission = "procurement.manage"
    read_only_fields = ("id", "created_at", "updated_at", "quantity_received", "line_total")
    relation_scopes = {"purchase_order": "supermarket"}

    @staticmethod
    def recalculate(order):
        subtotal = Decimal("0.00")
        tax_total = Decimal("0.00")
        for item in order.items.all():
            line = (item.quantity_ordered * item.unit_cost).quantize(Decimal("0.01"))
            subtotal += line
            tax_total += (line * item.tax_rate / Decimal("100")).quantize(Decimal("0.01"))
        order.subtotal = subtotal
        order.tax_amount = tax_total
        order.total_amount = subtotal + tax_total
        order.save(update_fields=["subtotal", "tax_amount", "total_amount", "updated_at"])

    def perform_create(self, serializer):
        order = serializer.validated_data["purchase_order"]
        if order.status != PurchaseOrder.Status.DRAFT:
            raise DRFValidationError("Items can only be added to draft purchase orders.")
        qty = serializer.validated_data["quantity_ordered"]
        cost = serializer.validated_data["unit_cost"]
        item = serializer.save(line_total=(qty * cost).quantize(Decimal("0.01")), quantity_received=0)
        self.recalculate(order)
        record_audit_event(actor=self.request.user, action="procurement.purchase_order_item.created", scope="supermarket", target=item, supermarket=order.supermarket, details={"purchase_order_id": str(order.pk)})

    def perform_update(self, serializer):
        order = serializer.instance.purchase_order
        if order.status != PurchaseOrder.Status.DRAFT:
            raise DRFValidationError("Only draft purchase-order items can be edited.")
        item = serializer.save(line_total=(serializer.validated_data.get("quantity_ordered", serializer.instance.quantity_ordered) * serializer.validated_data.get("unit_cost", serializer.instance.unit_cost)).quantize(Decimal("0.01")))
        self.recalculate(order)
        record_audit_event(actor=self.request.user, action="procurement.purchase_order_item.updated", scope="supermarket", target=item, supermarket=order.supermarket, details={"purchase_order_id": str(order.pk)})


class GoodsReceiptItemViewSet(TenantModelViewSet):
    model = GoodsReceiptItem
    tenant_lookup = "receipt__purchase_order__supermarket"
    read_permission = "procurement.view"
    write_permission = "procurement.receive"
    read_only_fields = ("id", "created_at", "updated_at")
    relation_scopes = {"receipt": "purchase_order__supermarket", "purchase_order_item": "purchase_order__supermarket"}

    def perform_create(self, serializer):
        receipt = serializer.validated_data["receipt"]
        if receipt.status != GoodsReceipt.Status.DRAFT:
            raise DRFValidationError("Receipt items can only be added to draft goods receipts.")
        super().perform_create(serializer)

    def perform_update(self, serializer):
        if serializer.instance.receipt.status != GoodsReceipt.Status.DRAFT:
            raise DRFValidationError("Only draft goods receipt items can be edited.")
        super().perform_update(serializer)


class SupplierBillViewSet(TenantModelViewSet):
    model = SupplierBill
    tenant_lookup = "supermarket"
    read_permission = "procurement.view"
    write_permission = "procurement.manage"
    read_only_fields = ("id", "created_at", "updated_at", "supermarket", "amount_paid", "status")
    relation_scopes = {"supplier": "supermarket", "purchase_order": "supermarket"}

    @action(detail=True, methods=["post"])
    def approve(self, request, pk=None):
        bill = self.get_object()
        if bill.status != SupplierBill.Status.DRAFT:
            raise DRFValidationError("Only draft supplier bills can be approved.")
        bill.status = SupplierBill.Status.APPROVED
        bill.save(update_fields=["status", "updated_at"])
        return Response(self.get_serializer(bill).data)


class SupplierPaymentViewSet(TenantModelViewSet):
    model = SupplierPayment
    tenant_lookup = "bill__supermarket"
    read_permission = "procurement.view"
    write_permission = "procurement.manage"
    read_only_fields = ("id", "created_at", "updated_at", "recorded_by")
    relation_scopes = {"bill": "supermarket"}
    forced_fields = {"recorded_by": "user"}
    http_method_names = ["get", "post", "head", "options"]

    def perform_create(self, serializer):
        with transaction.atomic():
            bill = SupplierBill.objects.select_for_update().get(pk=serializer.validated_data["bill"].pk, supermarket=self.get_membership().supermarket)
            if bill.status not in {SupplierBill.Status.APPROVED, SupplierBill.Status.PART_PAID}:
                raise DRFValidationError("Only approved supplier bills can receive payments.")
            amount = serializer.validated_data["amount"]
            if amount <= 0 or bill.amount_paid + amount > bill.total_amount:
                raise DRFValidationError("Supplier payment exceeds the unpaid bill balance.")
            payment = serializer.save(recorded_by=self.request.user)
            bill.amount_paid += amount
            bill.status = SupplierBill.Status.PAID if bill.amount_paid == bill.total_amount else SupplierBill.Status.PART_PAID
            bill.save(update_fields=["amount_paid", "status", "updated_at"])
            from audit.services import record_audit_event
            record_audit_event(actor=self.request.user, action="procurement.supplier_payment.recorded", scope="supermarket", target=payment, supermarket=bill.supermarket, details={"bill_number": bill.bill_number, "amount": str(amount)})


class LeaveRequestViewSet(TenantModelViewSet):
    model = LeaveRequest
    tenant_lookup = "employee__membership__supermarket"
    read_permission = "hr.view"
    write_permission = "hr.manage"
    read_only_fields = ("id", "created_at", "updated_at", "status", "reviewed_by", "reviewed_at")
    relation_scopes = {"employee": "membership__supermarket", "leave_type": "supermarket"}

    @action(detail=True, methods=["post"])
    def review(self, request, pk=None):
        leave = self.get_object()
        decision = request.data.get("decision")
        if leave.status != LeaveRequest.Status.PENDING:
            raise DRFValidationError("Only pending leave requests can be reviewed.")
        if decision not in {"approved", "rejected"}:
            raise DRFValidationError("Decision must be approved or rejected.")
        leave.status = decision
        leave.reviewed_by = request.user
        leave.reviewed_at = timezone.now()
        leave.save(update_fields=["status", "reviewed_by", "reviewed_at", "updated_at"])
        from audit.services import record_audit_event
        record_audit_event(actor=request.user, action=f"hr.leave.{decision}", scope="supermarket", target=leave, supermarket=leave.employee.membership.supermarket, details={"employee_id": str(leave.employee_id)})
        return Response(self.get_serializer(leave).data)


class PayrollRunViewSet(TenantModelViewSet):
    model = PayrollRun
    tenant_lookup = "supermarket"
    read_permission = "payroll.view"
    write_permission = "payroll.manage"
    read_only_fields = ("id", "created_at", "updated_at", "supermarket", "status", "prepared_by", "approved_by")
    forced_fields = {"prepared_by": "user"}

    @action(detail=True, methods=["post"])
    def prepare(self, request, pk=None):
        run = self.get_object()
        if run.status != PayrollRun.Status.DRAFT:
            raise DRFValidationError("Only draft payroll runs can be prepared.")
        from hr.services import prepare_payroll_run
        try:
            run = prepare_payroll_run(run=run, actor=request.user)
        except Exception as exc:
            raise DRFValidationError(str(exc))
        from audit.services import record_audit_event
        record_audit_event(actor=request.user, action="payroll.run.prepared", scope="supermarket", target=run, supermarket=run.supermarket, details={"payroll_run_id": str(run.pk)})
        return Response(self.get_serializer(run).data)

    @action(detail=True, methods=["post"])
    def approve(self, request, pk=None):
        run = self.get_object()
        if run.status != PayrollRun.Status.DRAFT:
            raise DRFValidationError("Only draft payroll runs can be approved.")
        if not run.items.exists():
            raise DRFValidationError("A payroll run must contain at least one employee item.")
        run.status = PayrollRun.Status.APPROVED
        run.approved_by = request.user
        run.save(update_fields=["status", "approved_by", "updated_at"])
        from audit.services import record_audit_event
        record_audit_event(actor=request.user, action="payroll.run.approved", scope="supermarket", target=run, supermarket=run.supermarket, details={"period_start": str(run.period_start), "period_end": str(run.period_end)})
        return Response(self.get_serializer(run).data)


class ExpenseViewSet(TenantModelViewSet):
    model = Expense
    tenant_lookup = "entity__supermarket"
    read_permission = "finance.view"
    write_permission = "finance.expenses.manage"
    read_only_fields = ("id", "created_at", "updated_at", "status", "recorded_by", "approved_by")
    relation_scopes = {"entity": "supermarket", "category": "entity__supermarket", "financial_account": "entity__supermarket"}
    forced_fields = {"recorded_by": "user"}

    @action(detail=True, methods=["post"])
    def approve(self, request, pk=None):
        expense = self.get_object()
        if expense.status != Expense.Status.DRAFT:
            raise DRFValidationError("Only draft expenses can be approved.")
        expense.status = Expense.Status.APPROVED
        expense.approved_by = request.user
        expense.save(update_fields=["status", "approved_by", "updated_at"])
        from audit.services import record_audit_event
        record_audit_event(actor=request.user, action="finance.expense.approved", scope="supermarket", target=expense, supermarket=expense.entity.supermarket, details={"expense_number": expense.expense_number, "amount": str(expense.amount)})
        return Response(self.get_serializer(expense).data)


class PlatformUserViewSet(viewsets.ReadOnlyModelViewSet):
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        if not (is_iwacu_super_admin(self.request.user) or user_has_platform_permission(self.request.user, "platform.users.view")):
            return User.objects.none()
        qs = User.objects.all().order_by("email")
        email = self.request.query_params.get("email")
        if email:
            qs = qs.filter(email__icontains=email)
        return qs

    def get_serializer_class(self):
        return make_model_serializer(User, exclude=("password", "last_login", "is_superuser", "is_staff", "date_joined"), read_only=("id", "is_active"))

    @action(detail=True, methods=["post"])
    def suspend(self, request, pk=None):
        if not (is_iwacu_super_admin(request.user) or user_has_platform_permission(request.user, "platform.users.suspend")):
            raise PermissionDenied("You cannot suspend platform users.")
        target = self.get_object()
        if target.pk == request.user.pk:
            raise DRFValidationError("You cannot suspend your own account.")
        target.is_active = False
        target.save(update_fields=["is_active"])
        ApiToken.objects.filter(user=target, is_active=True).update(is_active=False)
        from audit.services import record_audit_event
        record_audit_event(actor=request.user, action="platform.user.suspended", scope="platform", target=target, details={"email": target.email})
        return Response(self.get_serializer(target).data)

    @action(detail=True, methods=["post"])
    def reactivate(self, request, pk=None):
        if not is_iwacu_super_admin(request.user):
            raise PermissionDenied("Only the IWACU Super Admin can reactivate platform users.")
        target = self.get_object()
        target.is_active = True
        target.save(update_fields=["is_active"])
        from audit.services import record_audit_event
        record_audit_event(actor=request.user, action="platform.user.reactivated", scope="platform", target=target, details={"email": target.email})
        return Response(self.get_serializer(target).data)


class PlatformCommissionEntryViewSet(viewsets.ReadOnlyModelViewSet):
    permission_classes = [IsAuthenticated, PlatformPermission]
    read_permission = "platform.finance.view"
    write_permission = "platform.commissions.manage"
    http_method_names = ["get", "post", "head", "options"]

    def get_queryset(self):
        return CommissionEntry.objects.all().select_related("order", "supermarket")

    def get_serializer_class(self):
        return make_model_serializer(CommissionEntry, read_only=("id", "created_at", "updated_at", "order", "supermarket", "gross_amount", "commission_rate", "commission_amount", "status"))

    def create(self, request, *args, **kwargs):
        raise PermissionDenied("Commission entries are created by the commission calculation service.")

    @action(detail=False, methods=["post"])
    def calculate(self, request):
        order = Order.objects.filter(pk=request.data.get("order")).first()
        if order is None:
            raise DRFValidationError("Order was not found.")
        from platform_ops.services import calculate_order_commission
        try:
            entry = calculate_order_commission(order)
        except Exception as exc:
            raise DRFValidationError(str(exc))
        from audit.services import record_audit_event
        record_audit_event(actor=request.user, action="platform.commission.calculated", scope="platform", target=entry, details={"order_id": str(order.pk), "commission_amount": str(entry.commission_amount)})
        return Response(self.get_serializer(entry).data, status=201)



# Helper for dynamic tenant/platform CRUD registrations.

def register_tenant(router, prefix, model, tenant_lookup, read_permission, write_permission=None, *, read_only=False, read_only_fields=(), relation_scopes=None, forced_fields=None):
    base = ReadOnlyTenantModelViewSet if read_only else TenantModelViewSet
    attrs = {
        "model": model,
        "tenant_lookup": tenant_lookup,
        "read_permission": read_permission,
        "write_permission": write_permission if write_permission is not None else read_permission,
        "read_only_fields": tuple(read_only_fields) or ("id", "created_at", "updated_at"),
        "relation_scopes": dict(relation_scopes or {}),
        "forced_fields": dict(forced_fields or {}),
        "__module__": __name__,
    }
    cls = type(f"{model.__name__}ApiViewSet", (base,), attrs)
    router.register(prefix, cls, basename=prefix.replace("/", "-"))


def register_platform(router, prefix, model, read_permission, write_permission=None, *, read_only=False, read_only_fields=(), relation_scopes=None):
    base = PlatformModelViewSet
    attrs = {
        "model": model,
        "read_permission": read_permission,
        "write_permission": write_permission if write_permission is not None else read_permission,
        "read_only_fields": tuple(read_only_fields) or ("id", "created_at", "updated_at"),
        "relation_scopes": dict(relation_scopes or {}),
        "__module__": __name__,
    }
    if read_only:
        attrs["http_method_names"] = ["get", "head", "options"]
    cls = type(f"Platform{model.__name__}ApiViewSet", (base,), attrs)
    router.register(prefix, cls, basename=prefix.replace("/", "-"))


router = DefaultRouter()

# Public/global catalogue.
router.register("businesses", PublicBusinessViewSet, basename="public-business")
router.register("branches", PublicBranchViewSet, basename="public-branch")
router.register("variants", PublicProductVariantViewSet, basename="public-variant")
router.register("payment-methods", AvailablePaymentMethodViewSet, basename="available-payment-method")
router.register("orders", MyOrderViewSet, basename="customer-order")
router.register("my-checkouts", MyCheckoutViewSet, basename="my-checkout")
router.register("my-returns", CustomerReturnViewSet, basename="customer-return")
router.register("my-return-items", CustomerReturnItemViewSet, basename="customer-return-item")
router.register("business/returns", BusinessReturnRequestViewSet, basename="business-return")
router.register("business/orders", SupermarketOrderViewSet, basename="business-order")
router.register("my-payments", MyPaymentViewSet, basename="my-payment")
router.register("my-refunds", MyRefundViewSet, basename="my-refund")
router.register("notifications", NotificationViewSet, basename="notification")
router.register("support/tickets", SupportTicketViewSet, basename="support-ticket")
router.register("support/messages", SupportMessageViewSet, basename="support-message")
router.register("audit/logs", AuditLogViewSet, basename="audit-log")
router.register("access/permissions", PermissionCatalogueViewSet, basename="permission-catalogue")
router.register("access/platform-roles", PlatformRoleViewSet, basename="platform-role")
router.register("access/platform-user-roles", PlatformUserRoleViewSet, basename="platform-user-role")
router.register("access/supermarket-roles", SupermarketRoleViewSet, basename="supermarket-role")
router.register("platform/applications", PartnerApplicationViewSet, basename="partner-application")
router.register("platform/users", PlatformUserViewSet, basename="platform-user")
router.register("platform/supermarkets", PlatformSupermarketViewSet, basename="platform-supermarket")
router.register("platform/catalog/reviews", PlatformProductReviewViewSet, basename="platform-product-review")
router.register("platform/refunds", PlatformRefundViewSet, basename="platform-refund")
router.register("inventory/stock-movements", StockMovementViewSet, basename="stock-movement")
router.register("inventory/stock-transfers", StockTransferViewSet, basename="stock-transfer")
router.register("inventory/stock-adjustments", StockAdjustmentViewSet, basename="stock-adjustment")
router.register("inventory/stock-counts", StockCountViewSet, basename="stock-count")
router.register("procurement/goods-receipts", GoodsReceiptViewSet, basename="goods-receipt")
router.register("sales/register-sessions", RegisterSessionViewSet, basename="register-session")
router.register("delivery/deliveries", DeliveryViewSet, basename="delivery")
router.register("finance/journal-entries", JournalEntryViewSet, basename="journal-entry")

# Supermarket structure and workforce.
register_tenant(router, "business/memberships", TenantMembership, "supermarket", "memberships.view", "memberships.manage", read_only_fields=("id", "created_at", "updated_at", "supermarket", "invited_by", "joined_at"), relation_scopes={"user": "is_active"}, forced_fields={"invited_by": "user"})
register_tenant(router, "business/departments", Department, "supermarket", "employees.view", "employees.update", read_only_fields=("id", "created_at", "updated_at", "supermarket"))
register_tenant(router, "business/job-positions", JobPosition, "supermarket", "employees.view", "employees.update", read_only_fields=("id", "created_at", "updated_at", "supermarket"))
router.register("business/employees", EmployeeViewSet, basename="business-employee")
register_tenant(router, "business/employee-branch-assignments", EmployeeBranchAssignment, "employee__membership__supermarket", "employees.view", "employees.update", relation_scopes={"employee": "membership__supermarket", "branch": "supermarket"})
register_tenant(router, "business/manage/branches", Branch, "supermarket", "branches.view", "branches.manage", read_only_fields=("id", "created_at", "updated_at", "supermarket", "country"))

# Tenant catalogue, offers and pricing.
router.register("tenant-products", TenantProductViewSet, basename="tenant-product")
router.register("manage/listings", ManageBranchListingViewSet, basename="manage-listing")
router.register("catalog/price-history", ProductPriceHistoryViewSet, basename="price-history")

# Inventory.
register_tenant(router, "inventory/locations", InventoryLocation, "branch__supermarket", "inventory.view", "inventory.adjust", relation_scopes={"branch": "supermarket"})
register_tenant(router, "inventory/stock-balances", StockBalance, "listing__tenant_product__supermarket", "inventory.view", read_only=True, relation_scopes={"listing": "tenant_product__supermarket", "location": "branch__supermarket"})
register_tenant(router, "inventory/reservations", StockReservation, "listing__tenant_product__supermarket", "inventory.view", read_only=True)
router.register("inventory/stock-transfer-items", StockTransferItemViewSet, basename="stock-transfer-item")
router.register("inventory/stock-adjustment-items", StockAdjustmentItemViewSet, basename="stock-adjustment-item")
router.register("inventory/stock-count-items", StockCountItemViewSet, basename="stock-count-item")
register_tenant(router, "inventory/product-batches", ProductBatch, "listing__tenant_product__supermarket", "inventory.view", "inventory.adjust", relation_scopes={"listing": "tenant_product__supermarket"})
register_tenant(router, "inventory/batch-stock", BatchStock, "batch__listing__tenant_product__supermarket", "inventory.view", "inventory.adjust", relation_scopes={"batch": "listing__tenant_product__supermarket", "location": "branch__supermarket"})

# Procurement.
register_tenant(router, "procurement/suppliers", Supplier, "supermarket", "procurement.view", "procurement.manage", read_only_fields=("id", "created_at", "updated_at", "supermarket"))
register_tenant(router, "procurement/supplier-products", SupplierProduct, "supplier__supermarket", "procurement.view", "procurement.manage", relation_scopes={"supplier": "supermarket"})
router.register("procurement/purchase-orders", PurchaseOrderViewSet, basename="purchase-order")
router.register("procurement/purchase-order-items", PurchaseOrderItemViewSet, basename="purchase-order-item")
router.register("procurement/goods-receipt-items", GoodsReceiptItemViewSet, basename="goods-receipt-item")
router.register("procurement/supplier-bills", SupplierBillViewSet, basename="supplier-bill")
register_tenant(router, "procurement/supplier-bill-items", SupplierBillItem, "bill__supermarket", "procurement.view", "procurement.manage", relation_scopes={"bill": "supermarket"})
router.register("procurement/supplier-payments", SupplierPaymentViewSet, basename="supplier-payment")
register_tenant(router, "procurement/supplier-returns", SupplierReturn, "supplier__supermarket", "procurement.view", "procurement.manage", read_only_fields=("id", "created_at", "updated_at", "created_by"), relation_scopes={"supplier": "supermarket", "receipt": "purchase_order__supermarket"}, forced_fields={"created_by": "user"})
register_tenant(router, "procurement/supplier-return-items", SupplierReturnItem, "supplier_return__supplier__supermarket", "procurement.view", "procurement.manage", relation_scopes={"supplier_return": "supplier__supermarket"})

# POS and sales.
register_tenant(router, "sales/cash-registers", CashRegister, "branch__supermarket", "sales.view", "sales.create", relation_scopes={"branch": "supermarket"})
register_tenant(router, "sales/cash-movements", CashMovement, "session__register__branch__supermarket", "sales.view", "sales.create", read_only_fields=("id", "created_at", "updated_at", "performed_by"), relation_scopes={"session": "register__branch__supermarket"}, forced_fields={"performed_by": "user"})
register_tenant(router, "sales/receipts", SaleRecord, "register_session__register__branch__supermarket", "sales.view", read_only=True, relation_scopes={"register_session": "register__branch__supermarket"})

# Payments.
register_tenant(router, "business/payment-methods", PaymentMethod, "supermarket", "payments.view", "payments.record", read_only_fields=("id", "created_at", "updated_at", "supermarket"))
register_tenant(router, "business/payments", Payment, "order__supermarket", "payments.view", read_only=True)
register_tenant(router, "business/payment-allocations", PaymentAllocation, "order__supermarket", "payments.view", read_only=True)
register_tenant(router, "business/refund-transactions", RefundTransaction, "refund__order__supermarket", "payments.view", read_only=True)

# Delivery.
register_tenant(router, "delivery/zones", DeliveryZone, "supermarket", "delivery.view", "delivery.manage", read_only_fields=("id", "created_at", "updated_at", "supermarket"))
register_tenant(router, "delivery/fee-rules", DeliveryFeeRule, "zone__supermarket", "delivery.view", "delivery.manage", relation_scopes={"zone": "supermarket"})
register_tenant(router, "delivery/partners", DeliveryPartner, "supermarket", "delivery.view", "delivery.manage", read_only_fields=("id", "created_at", "updated_at", "supermarket"))
register_tenant(router, "delivery/assignments", DeliveryAssignment, "delivery__order__supermarket", "delivery.view", read_only=True)
register_tenant(router, "delivery/events", DeliveryEvent, "delivery__order__supermarket", "delivery.view", read_only=True, read_only_fields=("id", "created_at", "updated_at", "recorded_by"), relation_scopes={"delivery": "order__supermarket"})

# Customer records managed by a supermarket.
register_tenant(router, "customers/records", TenantCustomer, "supermarket", "customers.view", "customers.manage", read_only_fields=("id", "created_at", "updated_at", "supermarket"))
register_tenant(router, "customers/groups", CustomerGroup, "supermarket", "customers.view", "customers.manage", read_only_fields=("id", "created_at", "updated_at", "supermarket"))
register_tenant(router, "customers/group-members", CustomerGroupMember, "group__supermarket", "customers.view", "customers.manage", relation_scopes={"group": "supermarket", "customer": "supermarket"})
register_tenant(router, "customers/loyalty-programs", LoyaltyProgram, "supermarket", "customers.view", "loyalty.manage", read_only_fields=("id", "created_at", "updated_at", "supermarket"))
register_tenant(router, "customers/loyalty-accounts", LoyaltyAccount, "program__supermarket", "customers.view", "loyalty.manage", read_only_fields=("id", "created_at", "updated_at", "current_points"), relation_scopes={"program": "supermarket", "customer": "supermarket"})
register_tenant(router, "customers/loyalty-transactions", LoyaltyTransaction, "account__program__supermarket", "customers.view", "loyalty.manage", read_only=True)

# HR and payroll.
register_tenant(router, "hr/contracts", EmployeeContract, "employee__membership__supermarket", "hr.view", "hr.manage", relation_scopes={"employee": "membership__supermarket"})
register_tenant(router, "hr/shifts", WorkShift, "supermarket", "hr.view", "hr.manage", read_only_fields=("id", "created_at", "updated_at", "supermarket"))
register_tenant(router, "hr/shift-assignments", EmployeeShiftAssignment, "employee__membership__supermarket", "hr.view", "hr.manage", relation_scopes={"employee": "membership__supermarket", "shift": "supermarket"})
register_tenant(router, "hr/attendance", AttendanceRecord, "employee__membership__supermarket", "hr.view", "hr.manage", read_only_fields=("id", "created_at", "updated_at", "recorded_by"), relation_scopes={"employee": "membership__supermarket"}, forced_fields={"recorded_by": "user"})
register_tenant(router, "hr/leave-types", LeaveType, "supermarket", "hr.view", "hr.manage", read_only_fields=("id", "created_at", "updated_at", "supermarket"))
router.register("hr/leave-requests", LeaveRequestViewSet, basename="leave-request")
router.register("hr/payroll-runs", PayrollRunViewSet, basename="payroll-run")
register_tenant(router, "hr/payroll-components", PayrollComponent, "supermarket", "payroll.view", "payroll.manage", read_only_fields=("id", "created_at", "updated_at", "supermarket"))
register_tenant(router, "hr/payroll-items", PayrollItem, "payroll_run__supermarket", "payroll.view", "payroll.manage", relation_scopes={"payroll_run": "supermarket", "employee": "membership__supermarket"})
register_tenant(router, "hr/payroll-item-components", PayrollItemComponent, "payroll_item__payroll_run__supermarket", "payroll.view", "payroll.manage", relation_scopes={"payroll_item": "payroll_run__supermarket", "component": "supermarket"})

# Accounting.
register_tenant(router, "finance/accounting-entities", AccountingEntity, "supermarket", "finance.view", read_only=True)
register_tenant(router, "finance/chart-of-accounts", ChartOfAccount, "entity__supermarket", "finance.view", "finance.journals.manage", relation_scopes={"entity": "supermarket", "parent": "entity__supermarket"})
register_tenant(router, "finance/periods", AccountingPeriod, "entity__supermarket", "finance.view", "finance.journals.manage", relation_scopes={"entity": "supermarket"})
register_tenant(router, "finance/journal-lines", JournalLine, "entry__entity__supermarket", "finance.view", read_only=True)
register_tenant(router, "finance/accounts", FinancialAccount, "entity__supermarket", "finance.view", "finance.expenses.manage", relation_scopes={"entity": "supermarket"})
register_tenant(router, "finance/expense-categories", ExpenseCategory, "entity__supermarket", "finance.view", "finance.expenses.manage", relation_scopes={"entity": "supermarket"})
router.register("finance/expenses", ExpenseViewSet, basename="expense")
register_tenant(router, "finance/sales-invoices", SalesInvoice, "order__supermarket", "finance.view", read_only=True)
register_tenant(router, "finance/transactions", FinancialTransaction, "financial_account__entity__supermarket", "finance.view", read_only=True)
register_tenant(router, "finance/bank-reconciliations", BankReconciliation, "financial_account__entity__supermarket", "finance.view", "finance.reports.view", read_only_fields=("id", "created_at", "updated_at", "completed_by"), relation_scopes={"financial_account": "entity__supermarket"})
register_tenant(router, "finance/bank-reconciliation-items", BankReconciliationItem, "reconciliation__financial_account__entity__supermarket", "finance.view", "finance.reports.view", relation_scopes={"reconciliation": "financial_account__entity__supermarket", "transaction": "financial_account__entity__supermarket"})

# Platform operations.
register_platform(router, "platform/agreements", PartnerAgreement, "platform.partners.view", "platform.partners.approve", relation_scopes={"supermarket": "pk"})
register_platform(router, "platform/subscription-plans", SubscriptionPlan, "platform.subscriptions.manage", "platform.subscriptions.manage")
register_platform(router, "platform/subscriptions", TenantSubscription, "platform.subscriptions.manage", "platform.subscriptions.manage", relation_scopes={"supermarket": "pk"})
register_platform(router, "platform/subscription-invoices", SubscriptionInvoice, "platform.subscriptions.manage", "platform.subscriptions.manage", relation_scopes={"subscription": "pk"})
register_platform(router, "platform/commission-plans", CommissionPlan, "platform.commissions.manage", "platform.commissions.manage")
register_platform(router, "platform/commission-rules", TenantCommissionRule, "platform.commissions.manage", "platform.commissions.manage", relation_scopes={"supermarket": "pk", "plan": "pk"})
router.register("platform/commission-entries", PlatformCommissionEntryViewSet, basename="platform-commission-entry")
register_platform(router, "platform/payout-accounts", PayoutAccount, "platform.payouts.manage", "platform.payouts.manage", relation_scopes={"supermarket": "pk"})
register_platform(router, "platform/settlements", SellerSettlement, "platform.finance.view", "platform.payouts.manage", read_only_fields=("id", "created_at", "updated_at", "status", "approved_by"), relation_scopes={"supermarket": "pk"})
register_platform(router, "platform/settlement-lines", SellerSettlementLine, "platform.finance.view", "platform.payouts.manage", relation_scopes={"settlement": "pk", "commission_entry": "pk"})
register_platform(router, "platform/payouts", Payout, "platform.finance.view", "platform.payouts.manage", relation_scopes={"settlement": "pk", "payout_account": "pk"})

# Global reference data managed only by platform administrators.
register_platform(router, "platform/catalog/categories", ProductCategory, "platform.catalog.manage", "platform.catalog.manage")
register_platform(router, "platform/catalog/brands", Brand, "platform.catalog.manage", "platform.catalog.manage")
register_platform(router, "platform/catalog/units", UnitOfMeasure, "platform.catalog.manage", "platform.catalog.manage")
register_platform(router, "platform/catalog/tax-categories", TaxCategory, "platform.catalog.manage", "platform.catalog.manage")
register_platform(router, "platform/catalog/tax-rates", TaxRate, "platform.catalog.manage", "platform.catalog.manage", relation_scopes={"category": "pk"})
register_platform(router, "platform/catalog/products", Product, "platform.catalog.manage", "platform.catalog.manage", read_only_fields=("id", "created_at", "updated_at", "created_by"))
register_platform(router, "platform/catalog/product-attributes", ProductAttribute, "platform.catalog.manage", "platform.catalog.manage")
register_platform(router, "platform/catalog/product-attribute-values", ProductAttributeValue, "platform.catalog.manage", "platform.catalog.manage", relation_scopes={"variant": "pk", "attribute": "pk"})
register_platform(router, "platform/catalog/product-images", ProductImage, "platform.catalog.manage", "platform.catalog.manage", relation_scopes={"product": "pk"})

# Customer-owned records.
router.register("wishlists", type("WishlistApiViewSet", (UserOwnedModelViewSet,), {"model": Wishlist, "__module__": __name__}), basename="wishlist")
class WishlistItemViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated]
    def get_queryset(self):
        return WishlistItem.objects.filter(wishlist__user=self.request.user)
    def get_serializer_class(self):
        return make_model_serializer(WishlistItem, read_only=("id", "created_at", "updated_at"))
    def perform_create(self, serializer):
        wishlist = serializer.validated_data["wishlist"]
        if wishlist.user_id != self.request.user.pk:
            raise PermissionDenied("You cannot add items to another user's wishlist.")
        serializer.save()

router.register("wishlist-items", WishlistItemViewSet, basename="wishlist-item")
class ProductReviewPermission(permissions.BasePermission):
    def has_permission(self, request, view):
        return request.method in permissions.SAFE_METHODS or bool(request.user and request.user.is_authenticated)


class ProductReviewViewSet(viewsets.ModelViewSet):
    permission_classes = [ProductReviewPermission]
    http_method_names = ["get", "post", "head", "options"]

    def get_queryset(self):
        return ProductReview.objects.filter(status=ProductReview.Status.APPROVED).select_related("listing", "user")

    def get_serializer_class(self):
        return make_model_serializer(ProductReview, read_only=("id", "created_at", "updated_at", "user", "status"))

    def perform_create(self, serializer):
        order_item = serializer.validated_data.get("order_item")
        if order_item is None:
            raise DRFValidationError("A verified purchase is required to submit a product review.")
        if order_item.order.customer_id != self.request.user.pk:
            raise PermissionDenied("You can only review products from your own orders.")
        if order_item.order.status not in {Order.Status.DELIVERED, Order.Status.COMPLETED}:
            raise DRFValidationError("You can review a product after the order is delivered or completed.")
        if ProductReview.objects.filter(user=self.request.user, order_item=order_item).exists():
            raise DRFValidationError("You have already reviewed this purchased item.")
        serializer.save(user=self.request.user)

router.register("reviews", ProductReviewViewSet, basename="product-review")
router.register("platform/notification-templates", type("NotificationTemplateApiViewSet", (PlatformModelViewSet,), {
    "model": NotificationTemplate, "read_permission": "platform.settings.manage", "write_permission": "platform.settings.manage", "__module__": __name__,
}), basename="notification-template")
class SupportCategoryViewSet(PublicReadOnlyModelViewSet):
    model = SupportCategory
    def get_queryset(self):
        return SupportCategory.objects.filter(is_active=True)

router.register("support/categories", SupportCategoryViewSet, basename="support-category")

urlpatterns = [
    path("health/", HealthAPIView.as_view(), name="api-health"),
    path("inventory/stock-movements/create/", StockMovementCreateAPIView.as_view(), name="stock-movement-create"),
    path("sales/pos/", POSSaleAPIView.as_view(), name="pos-sale-create"),
    path("finance/journal-entries/post/", JournalPostAPIView.as_view(), name="journal-entry-post"),
    path("customers/profile/", CustomerProfileAPIView.as_view(), name="customer-profile"),
    path("business/profile/", BusinessProfileAPIView.as_view(), name="business-profile"),
    path("business/overview/", BusinessOverviewAPIView.as_view(), name="business-overview"),
    path("platform/overview/", PlatformOverviewAPIView.as_view(), name="platform-overview"),
    path("customers/notification-preferences/", NotificationPreferenceAPIView.as_view(), name="notification-preferences"),
    path("payments/create/", CustomerPaymentAPIView.as_view(), name="customer-payment-create"),
    path("payments/refund-request/", CustomerRefundAPIView.as_view(), name="customer-refund-request"),
    path("marketplace/coupons/validate/", CartCheckoutCouponView.as_view(), name="coupon-validate"),
    path("access/platform-roles/<uuid:role_id>/permissions/", PlatformPermissionGrantAPIView.as_view(), name="platform-role-permissions"),
    path("", include(router.urls)),
]
