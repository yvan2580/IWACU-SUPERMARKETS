"""Tenant-aware CRUD and workflow endpoints for IWACU business modules.

All tenant resources require an active membership selected with the
X-Supermarket-Membership header (or ?membership=<uuid>) and an RBAC permission.
Workflow mutations delegate to the domain services rather than changing
inventory, money, or order state directly in serializers.
"""
from decimal import Decimal
from uuid import UUID

from django.core.exceptions import PermissionDenied as DjangoPermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils import timezone
from rest_framework import permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError as DRFValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from api.permissions import selected_membership
from api.resource_serializers import make_model_serializer
from access_control.models import Role, AccessPermission, MembershipRole, PlatformUserRole, RolePermission
from access_control.permissions import (
    membership_has_permission,
    user_has_platform_permission,
    is_iwacu_super_admin,
)
from access_control.services import (
    assign_membership_role,
    revoke_membership_role,
    create_supermarket_role,
    set_supermarket_role_permissions,
    assign_platform_role,
    revoke_platform_role,
)
from audit.models import AuditLog
from audit.services import record_audit_event
from supermarkets.models import (
    Supermarket, Branch, TenantMembership, Department, JobPosition,
    Employee, EmployeeBranchAssignment,
)
from catalog.services import change_listing_price
from catalog.models import (
    ProductCategory, Brand, UnitOfMeasure, TaxCategory, TaxRate, Product,
    ProductVariant, ProductAttribute, ProductAttributeValue, ProductImage,
    TenantProduct, BranchListing, PriceHistory,
)
from inventory.models import (
    InventoryLocation, StockBalance, StockMovement, StockReservation,
    StockTransfer, StockTransferItem, StockAdjustment, StockAdjustmentItem,
    StockCount, StockCountItem, ProductBatch, BatchStock,
)
from inventory.services import apply_stock_movement, transfer_stock
from procurement.models import (
    Supplier, SupplierProduct, PurchaseOrder, PurchaseOrderItem, GoodsReceipt,
    GoodsReceiptItem, SupplierBill, SupplierBillItem, SupplierPayment,
    SupplierReturn, SupplierReturnItem,
)
from procurement.services import post_goods_receipt
from marketplace.models import (
    ShoppingCart, CartItem, MarketplaceCheckout, Order, OrderItem,
    OrderStatusHistory, OrderAddress, Coupon, CouponRedemption,
    ReturnRequest, ReturnItem,
)
from marketplace.services import create_checkout_from_cart
from sales.models import CashRegister, RegisterSession, CashMovement, SaleRecord
from sales.services import create_pos_sale, close_register_session
from payments.models import PaymentMethod, Payment, PaymentAllocation, Refund, RefundTransaction
from payments.services import request_refund, complete_refund
from delivery.models import (
    DeliveryZone, DeliveryFeeRule, DeliveryPartner, Delivery,
    DeliveryAssignment, DeliveryEvent,
)
from delivery.services import assign_delivery, update_delivery_status
from customers.models import (
    CustomerProfile, CustomerAddress, TenantCustomer, CustomerGroup,
    CustomerGroupMember, LoyaltyProgram, LoyaltyAccount, LoyaltyTransaction,
    Wishlist, WishlistItem, ProductReview,
)
from hr.models import (
    EmployeeContract, WorkShift, EmployeeShiftAssignment, AttendanceRecord,
    LeaveType, LeaveRequest, PayrollRun, PayrollComponent, PayrollItem,
    PayrollItemComponent,
)
from accounting.models import (
    AccountingEntity, ChartOfAccount, AccountingPeriod, JournalEntry,
    JournalLine, FinancialAccount, ExpenseCategory, Expense, SalesInvoice,
    FinancialTransaction, BankReconciliation, BankReconciliationItem,
)
from accounting.services import post_journal_entry, reverse_journal_entry
from platform_ops.models import (
    PartnerApplication, PartnerAgreement, SubscriptionPlan, TenantSubscription,
    SubscriptionInvoice, CommissionPlan, TenantCommissionRule, CommissionEntry,
    PayoutAccount, SellerSettlement, SellerSettlementLine, Payout,
)
from platform_ops.services import approve_partner_application, calculate_order_commission
from communications.models import Notification, NotificationPreference, NotificationTemplate
from support.models import SupportCategory, SupportTicket, SupportMessage, SupportAttachment
from api.models import ApiToken


class HasTenantResourcePermission(permissions.BasePermission):
    """Select tenant membership and enforce a read/write permission code."""

    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated or not request.user.is_active:
            return False
        membership = selected_membership(request)
        if membership is None:
            return False
        request.supermarket_membership = membership
        if request.method in permissions.SAFE_METHODS:
            code = view.read_permission
        elif getattr(view, "action", None) == "create":
            code = getattr(view, "create_permission", None) or view.write_permission
        else:
            code = getattr(view, "update_permission", None) or view.write_permission
        if not code:
            return False
        return membership_has_permission(membership, code)


class TenantModelViewSet(viewsets.ModelViewSet):
    # Generic tenant resources use soft deactivation/status transitions. Hard
    # deletion is deliberately disabled by default for operational records.
    http_method_names = ["get", "post", "put", "patch", "head", "options"]
    model = None
    tenant_lookup = "supermarket"
    read_permission = "catalog.view"
    write_permission = "catalog.manage"
    read_only_fields = ("id", "created_at", "updated_at")
    relation_scopes = {}
    forced_fields = {}
    serializer_name = None

    permission_classes = [permissions.IsAuthenticated, HasTenantResourcePermission]

    def get_membership(self):
        return getattr(self.request, "supermarket_membership", None) or selected_membership(self.request)

    def get_queryset(self):
        membership = self.get_membership()
        if membership is None or self.model is None:
            return self.model.objects.none()
        return self.model.objects.filter(**{self.tenant_lookup: membership.supermarket})

    def get_serializer_class(self):
        return make_model_serializer(
            self.model,
            read_only=self.read_only_fields,
            related_scope=self.relation_scopes,
            name=self.serializer_name,
        )

    def get_create_defaults(self):
        membership = self.get_membership()
        defaults = {}
        field_names = {field.name for field in self.model._meta.fields}
        if "supermarket" in field_names and self.tenant_lookup == "supermarket":
            defaults["supermarket"] = membership.supermarket
        for field_name, source in self.forced_fields.items():
            if source == "user":
                defaults[field_name] = self.request.user
            elif source == "supermarket":
                defaults[field_name] = membership.supermarket
            elif source == "employee":
                employee = getattr(membership, "employee", None)
                if employee is None:
                    raise ValidationError("Your supermarket membership has no employee record.")
                defaults[field_name] = employee
            elif source == "membership":
                defaults[field_name] = membership
        return defaults

    @transaction.atomic
    def perform_create(self, serializer):
        instance = serializer.save(**self.get_create_defaults())
        membership = self.get_membership()
        record_audit_event(
            actor=self.request.user,
            action=f"{self.model._meta.app_label}.{self.model._meta.model_name}.created",
            scope="supermarket",
            target=instance,
            supermarket=membership.supermarket,
            details={"model": self.model._meta.label},
        )

    @transaction.atomic
    def perform_update(self, serializer):
        changed_fields = sorted(serializer.validated_data.keys())
        instance = serializer.save()
        membership = self.get_membership()
        record_audit_event(
            actor=self.request.user,
            action=f"{self.model._meta.app_label}.{self.model._meta.model_name}.updated",
            scope="supermarket",
            target=instance,
            supermarket=membership.supermarket,
            details={"model": self.model._meta.label, "changed_fields": changed_fields},
        )


class ReadOnlyTenantModelViewSet(TenantModelViewSet):
    http_method_names = ["get", "head", "options"]
    write_permission = None


class PublicReadOnlyModelViewSet(viewsets.ReadOnlyModelViewSet):
    permission_classes = [permissions.AllowAny]
    model = None
    serializer_class = None

    def get_queryset(self):
        return self.model.objects.all()

    def get_serializer_class(self):
        return make_model_serializer(self.model, read_only=("id", "created_at", "updated_at"))


class UserOwnedModelViewSet(viewsets.ModelViewSet):
    model = None
    user_lookup = "user"
    read_only_fields = ("id", "created_at", "updated_at", "user")
    relation_scopes = {}
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        return self.model.objects.filter(**{self.user_lookup: self.request.user})

    def get_serializer_class(self):
        return make_model_serializer(self.model, read_only=self.read_only_fields, related_scope=self.relation_scopes)

    def perform_create(self, serializer):
        serializer.save(**{self.user_lookup.split("__")[0]: self.request.user})


# ---------------------------------------------------------------------------
# Catalog and marketplace read surfaces
# ---------------------------------------------------------------------------
class PublicBusinessViewSet(viewsets.ReadOnlyModelViewSet):
    permission_classes = [permissions.AllowAny]
    serializer_class = None

    def get_queryset(self):
        return Supermarket.objects.filter(status=Supermarket.Status.ACTIVE).order_by("business_name")

    def get_serializer_class(self):
        return make_model_serializer(
            Supermarket,
            exclude=("legal_name", "registration_number", "contact_email", "contact_phone"),
            read_only=("id", "created_at", "updated_at", "business_name", "slug", "website", "description", "default_currency", "status"),
        )


class PublicBranchViewSet(viewsets.ReadOnlyModelViewSet):
    permission_classes = [permissions.AllowAny]

    def get_queryset(self):
        qs = Branch.objects.filter(status=Branch.Status.ACTIVE, supermarket__status=Supermarket.Status.ACTIVE).select_related("supermarket")
        supermarket_id = self.request.query_params.get("supermarket")
        if supermarket_id:
            qs = qs.filter(supermarket_id=supermarket_id)
        return qs

    def get_serializer_class(self):
        return make_model_serializer(Branch, exclude=("email",), read_only=("id", "created_at", "updated_at", "supermarket", "country", "branch_name", "branch_code", "phone_number", "province", "district", "sector", "cell", "village", "street_address", "latitude", "longitude", "is_headquarters", "status"))


class PublicProductVariantViewSet(viewsets.ReadOnlyModelViewSet):
    permission_classes = [permissions.AllowAny]

    def get_queryset(self):
        return ProductVariant.objects.filter(is_active=True, product__status=Product.Status.ACTIVE).select_related("product", "unit")

    def get_serializer_class(self):
        return make_model_serializer(ProductVariant, read_only=("id", "created_at", "updated_at"))


class TenantProductViewSet(TenantModelViewSet):
    model = TenantProduct
    tenant_lookup = "supermarket"
    read_permission = "catalog.view"
    write_permission = "catalog.manage"
    read_only_fields = ("id", "created_at", "updated_at", "supermarket", "created_by")
    relation_scopes = {"variant": "product__status"}
    forced_fields = {"created_by": "user"}


class ManageBranchListingViewSet(TenantModelViewSet):
    model = BranchListing
    tenant_lookup = "tenant_product__supermarket"
    read_permission = "catalog.view"
    write_permission = "listings.manage"
    read_only_fields = ("id", "created_at", "updated_at", "selling_price")
    relation_scopes = {
        "tenant_product": "supermarket",
        "branch": "supermarket",
    }

    @action(detail=True, methods=["post", "patch"], url_path="change-price")
    def change_price(self, request, pk=None):
        listing = self.get_object()
        if not membership_has_permission(self.get_membership(), "pricing.manage"):
            raise PermissionDenied("You do not have permission to change listing prices.")
        new_price = request.data.get("new_price", request.data.get("selling_price"))
        if new_price is None:
            raise DRFValidationError({"new_price": "This field is required."})
        try:
            history = change_listing_price(
                listing=listing,
                new_price=new_price,
                changed_by=request.user,
                reason=request.data.get("reason", ""),
            )
        except (ValidationError, DjangoPermissionDenied, ValueError, TypeError) as exc:
            raise DRFValidationError(str(exc))
        listing.refresh_from_db()
        if history is not None:
            record_audit_event(
                actor=request.user,
                action="catalog.listing.price_changed",
                scope="supermarket",
                target=listing,
                supermarket=self.get_membership().supermarket,
                details={"old_price": str(history.old_price), "new_price": str(history.new_price), "reason": history.reason},
            )
        return Response(self.get_serializer(listing).data)


# ---------------------------------------------------------------------------
# Inventory workflows
# ---------------------------------------------------------------------------
class EmployeeViewSet(TenantModelViewSet):
    model = Employee
    tenant_lookup = "membership__supermarket"
    read_permission = "employees.view"
    create_permission = "employees.create"
    update_permission = "employees.update"
    write_permission = "employees.update"
    read_only_fields = ("id", "created_at", "updated_at")
    relation_scopes = {"membership": "supermarket", "department": "supermarket", "position": "supermarket"}

    @action(detail=True, methods=["post"])
    def terminate(self, request, pk=None):
        employee = self.get_object()
        if not membership_has_permission(self.get_membership(), "employees.terminate"):
            raise PermissionDenied("You do not have permission to terminate employees.")
        if employee.employment_status != Employee.EmploymentStatus.TERMINATED:
            employee.employment_status = Employee.EmploymentStatus.TERMINATED
            employee.save(update_fields=["employment_status", "updated_at"])
            record_audit_event(
                actor=request.user,
                action="employees.terminated",
                scope="supermarket",
                target=employee,
                supermarket=self.get_membership().supermarket,
                details={"employee_number": employee.employee_number},
            )
        return Response(self.get_serializer(employee).data)


class DraftParentChildViewSet(TenantModelViewSet):
    """Only allow child-line changes while the parent workflow is editable."""
    parent_field = None
    allowed_parent_statuses = ()

    def _check_parent_editable(self, parent):
        if parent.status not in self.allowed_parent_statuses:
            raise DRFValidationError("This document is no longer editable in its current status.")

    def perform_create(self, serializer):
        parent = serializer.validated_data[self.parent_field]
        self._check_parent_editable(parent)
        super().perform_create(serializer)

    def perform_update(self, serializer):
        parent = getattr(serializer.instance, self.parent_field)
        self._check_parent_editable(parent)
        super().perform_update(serializer)


class StockTransferItemViewSet(DraftParentChildViewSet):
    model = StockTransferItem
    tenant_lookup = "transfer__supermarket"
    parent_field = "transfer"
    allowed_parent_statuses = (StockTransfer.Status.DRAFT,)
    read_permission = "inventory.view"
    write_permission = "inventory.transfer"
    read_only_fields = ("id", "created_at", "updated_at", "quantity_received")
    relation_scopes = {"transfer": "supermarket", "listing": "tenant_product__supermarket"}


class StockAdjustmentItemViewSet(DraftParentChildViewSet):
    model = StockAdjustmentItem
    tenant_lookup = "adjustment__supermarket"
    parent_field = "adjustment"
    allowed_parent_statuses = (StockAdjustment.Status.DRAFT,)
    read_permission = "inventory.view"
    write_permission = "inventory.adjust"
    relation_scopes = {"adjustment": "supermarket", "listing": "tenant_product__supermarket"}


class StockCountItemViewSet(DraftParentChildViewSet):
    model = StockCountItem
    tenant_lookup = "stock_count__location__branch__supermarket"
    parent_field = "stock_count"
    allowed_parent_statuses = (StockCount.Status.OPEN,)
    read_permission = "inventory.view"
    write_permission = "inventory.count"
    read_only_fields = ("id", "created_at", "updated_at", "system_quantity", "variance")
    relation_scopes = {"stock_count": "location__branch__supermarket", "listing": "tenant_product__supermarket"}

    def perform_create(self, serializer):
        stock_count = serializer.validated_data["stock_count"]
        self._check_parent_editable(stock_count)
        listing = serializer.validated_data["listing"]
        balance = StockBalance.objects.filter(listing=listing, location=stock_count.location).first()
        system_quantity = balance.quantity_on_hand if balance else 0
        item = serializer.save(system_quantity=system_quantity)
        record_audit_event(actor=self.request.user, action="inventory.stock_count_item.created", scope="supermarket", target=item, supermarket=self.get_membership().supermarket, details={"stock_count_id": str(stock_count.pk), "listing_id": str(listing.pk)})


class StockTransferViewSet(TenantModelViewSet):
    model = StockTransfer
    tenant_lookup = "supermarket"
    read_permission = "inventory.view"
    write_permission = "inventory.transfer"
    read_only_fields = ("id", "created_at", "updated_at", "supermarket", "status", "requested_by", "approved_by")
    relation_scopes = {"source_location": "branch__supermarket", "destination_location": "branch__supermarket"}
    forced_fields = {"requested_by": "user"}

    @action(detail=True, methods=["post"])
    def approve(self, request, pk=None):
        transfer = self.get_object()
        if transfer.status not in {StockTransfer.Status.DRAFT, StockTransfer.Status.REQUESTED}:
            return Response({"detail": "Only draft or requested transfers can be approved."}, status=400)
        transfer.status = StockTransfer.Status.APPROVED
        transfer.approved_by = request.user
        transfer.full_clean()
        transfer.save(update_fields=["status", "approved_by", "updated_at"])
        return Response(self.get_serializer(transfer).data)

    @action(detail=True, methods=["post"])
    def receive(self, request, pk=None):
        transfer = self.get_object()
        try:
            transfer = transfer_stock(transfer=transfer, actor=request.user)
        except (ValidationError, DjangoPermissionDenied) as exc:
            raise DRFValidationError(str(exc))
        return Response(self.get_serializer(transfer).data)


class StockAdjustmentViewSet(TenantModelViewSet):
    model = StockAdjustment
    tenant_lookup = "supermarket"
    read_permission = "inventory.view"
    write_permission = "inventory.adjust"
    read_only_fields = ("id", "created_at", "updated_at", "supermarket", "status", "created_by", "approved_by")
    relation_scopes = {"location": "branch__supermarket"}
    forced_fields = {"created_by": "user"}

    @action(detail=True, methods=["post"])
    def approve(self, request, pk=None):
        adjustment = self.get_object()
        if adjustment.status != StockAdjustment.Status.DRAFT:
            return Response({"detail": "Only draft adjustments can be approved."}, status=400)
        try:
            with transaction.atomic():
                for item in adjustment.items.select_related("listing"):
                    movement_type = StockMovement.MovementType.ADJUSTMENT_IN if item.quantity_delta > 0 else StockMovement.MovementType.ADJUSTMENT_OUT
                    apply_stock_movement(
                        listing=item.listing,
                        location=adjustment.location,
                        quantity_delta=item.quantity_delta,
                        movement_type=movement_type,
                        performed_by=request.user,
                        reference_type="stock_adjustment",
                        reference_id=adjustment.pk,
                        notes=item.notes or adjustment.reason,
                    )
                adjustment.status = StockAdjustment.Status.APPROVED
                adjustment.approved_by = request.user
                adjustment.save(update_fields=["status", "approved_by", "updated_at"])
                record_audit_event(actor=request.user, action="inventory.adjustment.approved", scope="supermarket", target=adjustment, supermarket=adjustment.supermarket, details={"adjustment_number": adjustment.adjustment_number})
        except (ValidationError, DjangoPermissionDenied) as exc:
            raise DRFValidationError(str(exc))
        return Response(self.get_serializer(adjustment).data)


class StockCountViewSet(TenantModelViewSet):
    model = StockCount
    tenant_lookup = "location__branch__supermarket"
    read_permission = "inventory.view"
    write_permission = "inventory.count"
    read_only_fields = ("id", "created_at", "updated_at", "status", "counted_by", "approved_by", "counted_at")
    relation_scopes = {"location": "branch__supermarket"}
    forced_fields = {"counted_by": "user"}

    @action(detail=True, methods=["post"])
    def submit(self, request, pk=None):
        stock_count = self.get_object()
        if stock_count.status != StockCount.Status.OPEN:
            return Response({"detail": "Only open stock counts can be submitted."}, status=400)
        if not stock_count.items.exists():
            return Response({"detail": "Add at least one count item before submitting."}, status=400)
        stock_count.status = StockCount.Status.SUBMITTED
        stock_count.counted_at = timezone.now()
        stock_count.save(update_fields=["status", "counted_at", "updated_at"])
        return Response(self.get_serializer(stock_count).data)

    @action(detail=True, methods=["post"])
    def approve(self, request, pk=None):
        stock_count = self.get_object()
        if stock_count.status != StockCount.Status.SUBMITTED:
            return Response({"detail": "Only submitted stock counts can be approved."}, status=400)
        try:
            with transaction.atomic():
                for item in stock_count.items.select_related("listing"):
                    delta = item.counted_quantity - item.system_quantity
                    if delta:
                        movement_type = StockMovement.MovementType.ADJUSTMENT_IN if delta > 0 else StockMovement.MovementType.ADJUSTMENT_OUT
                        apply_stock_movement(
                            listing=item.listing, location=stock_count.location,
                            quantity_delta=delta, movement_type=movement_type,
                            performed_by=request.user, reference_type="stock_count",
                            reference_id=stock_count.pk, notes=item.notes or stock_count.count_number,
                        )
                stock_count.status = StockCount.Status.APPROVED
                stock_count.approved_by = request.user
                stock_count.save(update_fields=["status", "approved_by", "updated_at"])
                record_audit_event(actor=request.user, action="inventory.stock_count.approved", scope="supermarket", target=stock_count, supermarket=stock_count.location.branch.supermarket, details={"count_number": stock_count.count_number})
        except ValidationError as exc:
            raise DRFValidationError(str(exc))
        return Response(self.get_serializer(stock_count).data)


class StockMovementViewSet(ReadOnlyTenantModelViewSet):
    model = StockMovement
    tenant_lookup = "listing__tenant_product__supermarket"
    read_permission = "inventory.view"
    read_only_fields = ("id", "created_at", "updated_at")


class StockMovementCreateAPIView(APIView):
    permission_classes = [permissions.IsAuthenticated, HasTenantResourcePermission]
    read_permission = "inventory.view"
    write_permission = "inventory.adjust"

    def post(self, request):
        membership = request.supermarket_membership
        try:
            listing = BranchListing.objects.get(pk=request.data.get("listing"), tenant_product__supermarket=membership.supermarket)
            location = InventoryLocation.objects.get(pk=request.data.get("location"), branch__supermarket=membership.supermarket)
            movement = apply_stock_movement(
                listing=listing, location=location,
                quantity_delta=request.data.get("quantity_delta"),
                movement_type=request.data.get("movement_type"),
                performed_by=request.user,
                unit_cost=request.data.get("unit_cost"),
                reference_type=request.data.get("reference_type", ""),
                reference_id=request.data.get("reference_id", ""),
                notes=request.data.get("notes", ""),
            )
        except (BranchListing.DoesNotExist, InventoryLocation.DoesNotExist):
            raise DRFValidationError("Listing or inventory location was not found in the selected supermarket.")
        except (ValidationError, DjangoPermissionDenied, TypeError, ValueError) as exc:
            raise DRFValidationError(str(exc))
        return Response(make_model_serializer(StockMovement)(movement).data, status=status.HTTP_201_CREATED)


class GoodsReceiptViewSet(TenantModelViewSet):
    model = GoodsReceipt
    tenant_lookup = "purchase_order__supermarket"
    read_permission = "procurement.view"
    write_permission = "procurement.receive"
    read_only_fields = ("id", "created_at", "updated_at", "status", "received_by", "received_at")
    relation_scopes = {"purchase_order": "supermarket", "destination_location": "branch__supermarket"}
    forced_fields = {"received_by": "user"}

    @action(detail=True, methods=["post"])
    def post_receipt(self, request, pk=None):
        receipt = self.get_object()
        try:
            receipt = post_goods_receipt(receipt, actor=request.user)
        except (ValidationError, DjangoPermissionDenied, IntegrityError) as exc:
            raise DRFValidationError(str(exc))
        record_audit_event(actor=request.user, action="procurement.goods_receipt.posted", scope="supermarket", target=receipt, supermarket=receipt.purchase_order.supermarket, details={"receipt_number": receipt.receipt_number})
        return Response(self.get_serializer(receipt).data)


# ---------------------------------------------------------------------------
# POS workflows
# ---------------------------------------------------------------------------
class RegisterSessionViewSet(TenantModelViewSet):
    model = RegisterSession
    tenant_lookup = "register__branch__supermarket"
    read_permission = "sales.view"
    write_permission = "sales.create"
    read_only_fields = ("id", "created_at", "updated_at", "opened_by", "closed_by", "opening_cash", "closing_cash", "expected_cash", "opened_at", "closed_at", "status")
    relation_scopes = {"register": "branch__supermarket"}

    def perform_create(self, serializer):
        membership = self.get_membership()
        employee = getattr(membership, "employee", None)
        if employee is None:
            raise DRFValidationError("Your membership is not linked to an employee record.")
        opening_cash = self.request.data.get("opening_cash", "0")
        serializer.save(opened_by=employee, opening_cash=opening_cash, status=RegisterSession.Status.OPEN)

    @action(detail=True, methods=["post"])
    def close(self, request, pk=None):
        session = self.get_object()
        employee = getattr(self.get_membership(), "employee", None)
        if employee is None:
            raise DRFValidationError("Your membership is not linked to an employee record.")
        try:
            closed = close_register_session(session=session, closed_by=employee, closing_cash=request.data.get("closing_cash"))
        except (ValidationError, DjangoPermissionDenied, TypeError) as exc:
            raise DRFValidationError(str(exc))
        return Response(self.get_serializer(closed).data)


class POSSaleAPIView(APIView):
    permission_classes = [permissions.IsAuthenticated, HasTenantResourcePermission]
    read_permission = "sales.view"
    write_permission = "sales.create"

    def post(self, request):
        membership = request.supermarket_membership
        employee = getattr(membership, "employee", None)
        if employee is None:
            raise DRFValidationError("Your membership is not linked to an employee record.")
        try:
            session = RegisterSession.objects.get(
                pk=request.data.get("register_session"),
                register__branch__supermarket=membership.supermarket,
            )
            method = PaymentMethod.objects.get(
                pk=request.data.get("payment_method"),
                is_active=True,
            )
            if method.supermarket_id not in (None, membership.supermarket_id):
                raise DRFValidationError("Payment method does not belong to this supermarket.")
            items = []
            for raw_item in request.data.get("items", []):
                listing = BranchListing.objects.get(
                    pk=raw_item.get("listing"),
                    tenant_product__supermarket=membership.supermarket,
                )
                items.append({"listing": listing, "quantity": raw_item.get("quantity", 1)})
            with transaction.atomic():
                sale = create_pos_sale(
                    register_session=session,
                    cashier_employee=employee,
                    items=items,
                    note=request.data.get("note", ""),
                )
                # Cash is recorded as received at the till. Non-cash methods
                # remain initiated until an external terminal/provider confirms.
                is_cash = method.method_type == PaymentMethod.MethodType.CASH
                payment = Payment(
                    order=sale.order,
                    method=method,
                    amount=sale.order.total_amount,
                    currency=sale.order.currency,
                    status=Payment.Status.SUCCEEDED if is_cash else Payment.Status.INITIATED,
                    paid_at=timezone.now() if is_cash else None,
                )
                payment.full_clean()
                payment.save()
                if is_cash:
                    PaymentAllocation.objects.create(
                        payment=payment,
                        order=sale.order,
                        allocated_amount=payment.amount,
                    )
                    CashMovement.objects.create(
                        session=session,
                        movement_type=CashMovement.MovementType.CASH_IN,
                        amount=payment.amount,
                        reason=f"POS sale {sale.receipt_number}",
                        performed_by=request.user,
                    )
        except (RegisterSession.DoesNotExist, BranchListing.DoesNotExist, PaymentMethod.DoesNotExist):
            raise DRFValidationError("Register session, listing or payment method was not found in the selected supermarket.")
        except (ValidationError, DjangoPermissionDenied, IntegrityError, TypeError) as exc:
            raise DRFValidationError(str(exc))
        return Response({
            "sale": make_model_serializer(SaleRecord)(sale).data,
            "payment": make_model_serializer(Payment, read_only=("id", "created_at", "updated_at", "provider_reference", "status", "paid_at", "metadata"))(payment).data,
        }, status=status.HTTP_201_CREATED)


# ---------------------------------------------------------------------------
# Delivery workflows
# ---------------------------------------------------------------------------
class DeliveryViewSet(TenantModelViewSet):
    model = Delivery
    tenant_lookup = "order__supermarket"
    read_permission = "delivery.view"
    write_permission = "delivery.manage"
    read_only_fields = ("id", "created_at", "updated_at", "status", "delivered_at", "delivery_number")
    relation_scopes = {"order": "supermarket", "zone": "supermarket", "delivery_partner": "supermarket"}

    @action(detail=True, methods=["post"])
    def assign(self, request, pk=None):
        delivery = self.get_object()
        partner_id = request.data.get("partner")
        employee_id = request.data.get("employee")
        partner = DeliveryPartner.objects.filter(pk=partner_id, supermarket=delivery.order.supermarket).first() if partner_id else None
        employee = Employee.objects.filter(pk=employee_id, membership__supermarket=delivery.order.supermarket).first() if employee_id else None
        try:
            assignment = assign_delivery(delivery=delivery, assigned_by=request.user, partner=partner, employee=employee)
        except (ValidationError, DjangoPermissionDenied) as exc:
            raise DRFValidationError(str(exc))
        return Response(make_model_serializer(DeliveryAssignment)(assignment).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"])
    def update_status(self, request, pk=None):
        delivery = self.get_object()
        try:
            delivery = update_delivery_status(
                delivery=delivery,
                status=request.data.get("status"),
                actor=request.user,
                description=request.data.get("description", ""),
                latitude=request.data.get("latitude"),
                longitude=request.data.get("longitude"),
            )
        except (ValidationError, DjangoPermissionDenied) as exc:
            raise DRFValidationError(str(exc))
        return Response(self.get_serializer(delivery).data)


# ---------------------------------------------------------------------------
# Finance workflows
# ---------------------------------------------------------------------------
class JournalEntryViewSet(ReadOnlyTenantModelViewSet):
    model = JournalEntry
    tenant_lookup = "entity__supermarket"
    read_permission = "finance.view"
    read_only_fields = ("id", "created_at", "updated_at")

    @action(detail=True, methods=["post"])
    def reverse(self, request, pk=None):
        entry = self.get_object()
        try:
            reversal = reverse_journal_entry(
                original=entry,
                reversal_number=request.data.get("reversal_number", ""),
                reversal_date=request.data.get("reversal_date"),
                actor=request.user,
                description=request.data.get("description", "Reversal"),
            )
        except (ValidationError, DjangoPermissionDenied, IntegrityError) as exc:
            raise DRFValidationError(str(exc))
        return Response(make_model_serializer(JournalEntry)(reversal).data, status=status.HTTP_201_CREATED)


class JournalPostAPIView(APIView):
    permission_classes = [permissions.IsAuthenticated, HasTenantResourcePermission]
    read_permission = "finance.view"
    write_permission = "finance.journals.manage"

    def post(self, request):
        membership = request.supermarket_membership
        entity = AccountingEntity.objects.filter(supermarket=membership.supermarket, entity_type=AccountingEntity.EntityType.SUPERMARKET, is_active=True).first()
        if entity is None:
            raise DRFValidationError("The selected supermarket has no active accounting entity.")
        period = AccountingPeriod.objects.filter(pk=request.data.get("period"), entity=entity).first()
        if period is None:
            raise DRFValidationError("Accounting period was not found for this supermarket.")
        lines = []
        for raw in request.data.get("lines", []):
            account = ChartOfAccount.objects.filter(pk=raw.get("account"), entity=entity).first()
            if account is None:
                raise DRFValidationError("Every journal account must belong to this supermarket.")
            lines.append({"account": account, "description": raw.get("description", ""), "debit": raw.get("debit", 0), "credit": raw.get("credit", 0)})
        try:
            entry = post_journal_entry(
                entity=entity, period=period,
                entry_number=request.data.get("entry_number", ""),
                entry_date=request.data.get("entry_date"),
                description=request.data.get("description", ""),
                lines=lines, actor=request.user,
                source_type=request.data.get("source_type", ""),
                source_id=request.data.get("source_id", ""),
            )
        except (ValidationError, DjangoPermissionDenied, IntegrityError, KeyError, TypeError) as exc:
            raise DRFValidationError(str(exc))
        record_audit_event(actor=request.user, action="finance.journal.posted", scope="supermarket", target=entry, supermarket=membership.supermarket, details={"entry_number": entry.entry_number})
        return Response(make_model_serializer(JournalEntry)(entry).data, status=status.HTTP_201_CREATED)


# ---------------------------------------------------------------------------
# Platform operations and applications
# ---------------------------------------------------------------------------
class PartnerApplicationViewSet(viewsets.ModelViewSet):
    permission_classes = [permissions.IsAuthenticated]
    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_queryset(self):
        qs = PartnerApplication.objects.select_related("applicant", "reviewed_by", "resulting_supermarket")
        if is_iwacu_super_admin(self.request.user) or user_has_platform_permission(self.request.user, "platform.partners.view"):
            return qs
        return qs.filter(applicant=self.request.user)

    def get_serializer_class(self):
        readonly = ("id", "created_at", "updated_at", "applicant", "status", "reviewed_by", "reviewed_at", "resulting_supermarket")
        return make_model_serializer(PartnerApplication, read_only=readonly)

    def perform_create(self, serializer):
        serializer.save(applicant=self.request.user, status=PartnerApplication.Status.SUBMITTED)

    def update(self, request, *args, **kwargs):
        if not (is_iwacu_super_admin(request.user) or user_has_platform_permission(request.user, "platform.partners.approve")):
            raise PermissionDenied("You cannot review partner applications.")
        return super().update(request, *args, **kwargs)

    partial_update = update

    @action(detail=True, methods=["post"])
    def approve(self, request, pk=None):
        if not (is_iwacu_super_admin(request.user) or user_has_platform_permission(request.user, "platform.partners.approve")):
            raise PermissionDenied("You cannot approve partner applications.")
        application = self.get_object()
        try:
            supermarket = approve_partner_application(
                application=application,
                actor=request.user,
                first_branch_name=request.data.get("first_branch_name", "Main Branch"),
                branch_code=request.data.get("branch_code", "MAIN"),
            )
        except (ValidationError, DjangoPermissionDenied, IntegrityError) as exc:
            raise DRFValidationError(str(exc))
        return Response({"application_id": str(application.pk), "supermarket_id": str(supermarket.pk), "business_name": supermarket.business_name}, status=200)

    @action(detail=True, methods=["post"])
    def reject(self, request, pk=None):
        if not (is_iwacu_super_admin(request.user) or user_has_platform_permission(request.user, "platform.partners.approve")):
            raise PermissionDenied("You cannot reject partner applications.")
        application = self.get_object()
        if application.status not in {PartnerApplication.Status.SUBMITTED, PartnerApplication.Status.UNDER_REVIEW}:
            raise DRFValidationError("Only submitted or under-review applications can be rejected.")
        application.status = PartnerApplication.Status.REJECTED
        application.reviewed_by = request.user
        application.reviewed_at = timezone.now()
        application.notes = (application.notes + "\n" if application.notes else "") + request.data.get("reason", "Rejected by IWACU review.")
        application.save(update_fields=["status", "reviewed_by", "reviewed_at", "notes", "updated_at"])
        record_audit_event(actor=request.user, action="platform.partner.rejected", scope="platform", target=application, details={"reason": request.data.get("reason", "")})
        return Response(self.get_serializer(application).data)


class PlatformRoleViewSet(viewsets.ReadOnlyModelViewSet):
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        if not is_iwacu_super_admin(self.request.user) and not user_has_platform_permission(self.request.user, "platform.admins.view"):
            return Role.objects.none()
        return Role.objects.filter(scope=Role.Scope.PLATFORM, supermarket__isnull=True).prefetch_related("permissions")

    def get_serializer_class(self):
        return make_model_serializer(Role, read_only=("id", "created_at", "updated_at", "supermarket", "permissions"))


class PlatformUserRoleViewSet(viewsets.ModelViewSet):
    permission_classes = [permissions.IsAuthenticated]
    http_method_names = ["get", "post", "head", "options"]

    def get_queryset(self):
        allowed = is_iwacu_super_admin(self.request.user) or user_has_platform_permission(self.request.user, "platform.admins.view")
        if not allowed:
            return PlatformUserRole.objects.none()
        return PlatformUserRole.objects.select_related("user", "role", "assigned_by")

    def get_serializer_class(self):
        return make_model_serializer(PlatformUserRole, read_only=("id", "created_at", "updated_at"))

    def create(self, request, *args, **kwargs):
        if not is_iwacu_super_admin(request.user):
            raise PermissionDenied("Only the IWACU Super Admin can assign platform roles.")
        user = __import__("accounts.models", fromlist=["User"]).User.objects.filter(pk=request.data.get("user")).first()
        role = Role.objects.filter(pk=request.data.get("role"), scope=Role.Scope.PLATFORM, supermarket__isnull=True).first()
        if not user or not role:
            raise DRFValidationError("User or platform role was not found.")
        try:
            assignment = assign_platform_role(request.user, user, role)
        except (ValidationError, DjangoPermissionDenied) as exc:
            raise DRFValidationError(str(exc))
        return Response(self.get_serializer(assignment).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"])
    def revoke(self, request, pk=None):
        if not is_iwacu_super_admin(request.user):
            raise PermissionDenied("Only the IWACU Super Admin can revoke platform roles.")
        assignment = self.get_object()
        try:
            revoke_platform_role(request.user, assignment.user, assignment.role)
        except (ValidationError, DjangoPermissionDenied) as exc:
            raise DRFValidationError(str(exc))
        assignment.refresh_from_db()
        return Response(self.get_serializer(assignment).data)


class SupermarketRoleViewSet(TenantModelViewSet):
    model = Role
    tenant_lookup = "supermarket"
    read_permission = "roles.view"
    write_permission = "roles.manage"
    read_only_fields = ("id", "created_at", "updated_at", "supermarket", "scope", "is_system_role", "permissions")

    def get_queryset(self):
        return Role.objects.filter(supermarket=self.get_membership().supermarket, scope=Role.Scope.SUPERMARKET)

    def create(self, request, *args, **kwargs):
        membership = self.get_membership()
        try:
            role = create_supermarket_role(
                actor_membership=membership,
                name=request.data.get("name", ""),
                code=request.data.get("code", ""),
                description=request.data.get("description", ""),
                permission_codes=request.data.get("permission_codes", []),
            )
        except (ValidationError, DjangoPermissionDenied) as exc:
            raise DRFValidationError(str(exc))
        return Response(make_model_serializer(Role, read_only=("id", "created_at", "updated_at", "permissions"))(role).data, status=status.HTTP_201_CREATED)

    def update(self, request, *args, **kwargs):
        role = self.get_object()
        if role.is_system_role:
            raise PermissionDenied("System roles cannot be renamed or edited.")
        return super().update(request, *args, **kwargs)

    partial_update = update

    def destroy(self, request, *args, **kwargs):
        role = self.get_object()
        if role.is_system_role:
            raise PermissionDenied("System roles cannot be deleted.")
        if role.supermarket_members.exists():
            raise PermissionDenied("A role assigned to members cannot be deleted. Deactivate it instead.")
        raise PermissionDenied("Role deletion is disabled. Deactivate unused roles instead.")

    @action(detail=True, methods=["put", "patch"], url_path="permissions")
    def set_permissions(self, request, pk=None):
        role = self.get_object()
        try:
            set_supermarket_role_permissions(self.get_membership(), role, request.data.get("permission_codes", []))
        except (ValidationError, DjangoPermissionDenied) as exc:
            raise DRFValidationError(str(exc))
        return Response({"role": role.code, "permissions": list(role.permissions.values_list("code", flat=True))})

    @action(detail=True, methods=["post"], url_path="assign")
    def assign(self, request, pk=None):
        role = self.get_object()
        target = TenantMembership.objects.filter(pk=request.data.get("membership"), supermarket=self.get_membership().supermarket).first()
        if target is None:
            raise DRFValidationError("Target membership was not found in this supermarket.")
        try:
            assignment = assign_membership_role(self.get_membership(), target, role)
        except (ValidationError, DjangoPermissionDenied) as exc:
            raise DRFValidationError(str(exc))
        return Response(make_model_serializer(MembershipRole)(assignment).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"], url_path="revoke")
    def revoke(self, request, pk=None):
        role = self.get_object()
        target = TenantMembership.objects.filter(pk=request.data.get("membership"), supermarket=self.get_membership().supermarket).first()
        if target is None:
            raise DRFValidationError("Target membership was not found in this supermarket.")
        try:
            revoked = revoke_membership_role(self.get_membership(), target, role)
        except (ValidationError, DjangoPermissionDenied) as exc:
            raise DRFValidationError(str(exc))
        return Response({"revoked": revoked})


# ---------------------------------------------------------------------------
# Customer-owned resources, notifications and support
# ---------------------------------------------------------------------------
class BusinessProfileAPIView(APIView):
    permission_classes = [permissions.IsAuthenticated, HasTenantResourcePermission]
    read_permission = "branches.view"
    write_permission = "branches.manage"

    def get(self, request):
        market = request.supermarket_membership.supermarket
        serializer = make_model_serializer(
            Supermarket,
            read_only=("id", "created_at", "updated_at", "slug", "registration_number", "status"),
        )(market)
        return Response(serializer.data)

    def patch(self, request):
        market = request.supermarket_membership.supermarket
        serializer = make_model_serializer(
            Supermarket,
            read_only=("id", "created_at", "updated_at", "slug", "registration_number", "status"),
        )(market, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        market = serializer.save()
        return Response(serializer.data)


class BusinessOverviewAPIView(APIView):
    permission_classes = [permissions.IsAuthenticated, HasTenantResourcePermission]
    read_permission = "branches.view"
    write_permission = None

    def get(self, request):
        from django.db.models import Sum
        from marketplace.models import Order
        from procurement.models import PurchaseOrder, Supplier
        from inventory.models import InventoryLocation
        from catalog.models import BranchListing
        from supermarkets.models import Employee, Branch, TenantMembership
        market = request.supermarket_membership.supermarket
        orders = Order.objects.filter(supermarket=market)
        return Response({
            "supermarket": {"id": str(market.pk), "business_name": market.business_name, "status": market.status},
            "branches": Branch.objects.filter(supermarket=market).count(),
            "memberships": TenantMembership.objects.filter(supermarket=market).count(),
            "employees": Employee.objects.filter(membership__supermarket=market).count(),
            "active_listings": BranchListing.objects.filter(tenant_product__supermarket=market, is_active=True).count(),
            "inventory_locations": InventoryLocation.objects.filter(branch__supermarket=market, is_active=True).count(),
            "suppliers": Supplier.objects.filter(supermarket=market, is_active=True).count(),
            "purchase_orders": PurchaseOrder.objects.filter(supermarket=market).count(),
            "orders": orders.count(),
            "pending_orders": orders.filter(status=Order.Status.PENDING).count(),
            "completed_orders": orders.filter(status=Order.Status.COMPLETED).count(),
        })


class PlatformOverviewAPIView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        if not (is_iwacu_super_admin(request.user) or user_has_platform_permission(request.user, "platform.partners.view")):
            raise PermissionDenied("You cannot view the IWACU platform overview.")
        from django.contrib.auth import get_user_model
        from platform_ops.models import PartnerApplication, TenantSubscription, CommissionEntry
        from marketplace.models import Order
        from supermarkets.models import Supermarket
        data = {
            "users": get_user_model().objects.count(),
            "active_supermarkets": Supermarket.objects.filter(status=Supermarket.Status.ACTIVE).count(),
            "pending_applications": PartnerApplication.objects.filter(status=PartnerApplication.Status.SUBMITTED).count(),
            "total_applications": PartnerApplication.objects.count(),
            "active_subscriptions": TenantSubscription.objects.filter(status=TenantSubscription.Status.ACTIVE).count(),
            "marketplace_orders": Order.objects.filter(source=Order.Source.MARKETPLACE).count(),
        }
        if is_iwacu_super_admin(request.user) or user_has_platform_permission(request.user, "platform.finance.view"):
            data["confirmed_commission_entries"] = CommissionEntry.objects.filter(status=CommissionEntry.Status.CONFIRMED).count()
        return Response(data)


class CustomerProfileAPIView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        profile, _ = CustomerProfile.objects.get_or_create(user=request.user)
        return Response(make_model_serializer(CustomerProfile, read_only=("id", "created_at", "updated_at", "user"))(profile).data)

    def patch(self, request):
        profile, _ = CustomerProfile.objects.get_or_create(user=request.user)
        serializer = make_model_serializer(CustomerProfile, read_only=("id", "created_at", "updated_at", "user"))(profile, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        profile = serializer.save()
        return Response(serializer.data)


class NotificationViewSet(viewsets.ReadOnlyModelViewSet):
    permission_classes = [permissions.IsAuthenticated]
    model = Notification

    def get_queryset(self):
        return Notification.objects.filter(user=self.request.user)

    def get_serializer_class(self):
        return make_model_serializer(Notification, read_only=("id", "created_at", "updated_at", "user", "supermarket", "title", "message", "channel", "notification_type", "payload", "sent_at"))

    @action(detail=True, methods=["post"])
    def mark_read(self, request, pk=None):
        notification = self.get_object()
        if notification.read_at is None:
            notification.read_at = timezone.now()
            notification.save(update_fields=["read_at", "updated_at"])
        return Response(self.get_serializer(notification).data)

    @action(detail=False, methods=["post"])
    def mark_all_read(self, request):
        self.get_queryset().filter(read_at__isnull=True).update(read_at=timezone.now())
        return Response({"updated": self.get_queryset().filter(read_at__isnull=False).count()})


class NotificationPreferenceAPIView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        obj, _ = NotificationPreference.objects.get_or_create(user=request.user)
        return Response(make_model_serializer(NotificationPreference, read_only=("id", "created_at", "updated_at", "user"))(obj).data)

    def patch(self, request):
        obj, _ = NotificationPreference.objects.get_or_create(user=request.user)
        serializer = make_model_serializer(NotificationPreference, read_only=("id", "created_at", "updated_at", "user"))(obj, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        obj = serializer.save()
        return Response(serializer.data)


class SupportTicketViewSet(viewsets.ModelViewSet):
    permission_classes = [permissions.IsAuthenticated]
    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_queryset(self):
        qs = SupportTicket.objects.select_related("user", "supermarket", "category", "assigned_to").prefetch_related("messages")
        if is_iwacu_super_admin(self.request.user) or user_has_platform_permission(self.request.user, "platform.support.manage"):
            return qs
        membership = selected_membership(self.request)
        if membership and membership_has_permission(membership, "support.view"):
            return qs.filter(Q(user=self.request.user) | Q(supermarket=membership.supermarket))
        return qs.filter(user=self.request.user)

    def get_serializer_class(self):
        return make_model_serializer(SupportTicket, read_only=("id", "created_at", "updated_at", "ticket_number", "user", "status", "assigned_to", "resolved_at", "supermarket"))

    def perform_create(self, serializer):
        membership = selected_membership(self.request)
        serializer.save(user=self.request.user, supermarket=membership.supermarket if membership else None)

    @action(detail=True, methods=["post"])
    def assign(self, request, pk=None):
        if not (is_iwacu_super_admin(request.user) or user_has_platform_permission(request.user, "platform.support.manage")):
            raise PermissionDenied("Only IWACU support administrators can assign tickets.")
        ticket = self.get_object()
        from accounts.models import User
        assignee = User.objects.filter(pk=request.data.get("user"), is_active=True).first()
        if assignee is None:
            raise DRFValidationError("Active support assignee was not found.")
        ticket.assigned_to = assignee
        if ticket.status == SupportTicket.Status.OPEN:
            ticket.status = SupportTicket.Status.IN_PROGRESS
        ticket.save(update_fields=["assigned_to", "status", "updated_at"])
        record_audit_event(actor=request.user, action="support.ticket.assigned", scope="platform", target=ticket, supermarket=ticket.supermarket, details={"assignee_email": assignee.email})
        return Response(self.get_serializer(ticket).data)

    @action(detail=True, methods=["post"], url_path="status")
    def change_status(self, request, pk=None):
        if not (is_iwacu_super_admin(request.user) or user_has_platform_permission(request.user, "platform.support.manage")):
            raise PermissionDenied("Only IWACU support administrators can change ticket status.")
        ticket = self.get_object()
        new_status = request.data.get("status")
        valid_statuses = {choice for choice, _label in SupportTicket.Status.choices}
        if new_status not in valid_statuses:
            raise DRFValidationError({"status": "Invalid support ticket status."})
        ticket.status = new_status
        ticket.resolved_at = timezone.now() if new_status in {SupportTicket.Status.RESOLVED, SupportTicket.Status.CLOSED} else None
        ticket.save(update_fields=["status", "resolved_at", "updated_at"])
        record_audit_event(actor=request.user, action="support.ticket.status_changed", scope="platform", target=ticket, supermarket=ticket.supermarket, details={"status": new_status})
        return Response(self.get_serializer(ticket).data)


class SupportMessageViewSet(viewsets.ModelViewSet):
    permission_classes = [permissions.IsAuthenticated]
    http_method_names = ["get", "post", "head", "options"]

    def get_queryset(self):
        qs = SupportMessage.objects.select_related("ticket", "sender")
        is_support_staff = is_iwacu_super_admin(self.request.user) or user_has_platform_permission(
            self.request.user, "platform.support.manage"
        )
        membership = selected_membership(self.request)
        if is_support_staff:
            return qs
        if membership and membership_has_permission(membership, "support.view"):
            visible_tickets = SupportTicket.objects.filter(
                Q(user=self.request.user) | Q(supermarket=membership.supermarket)
            ).values("pk")
        else:
            visible_tickets = SupportTicket.objects.filter(user=self.request.user).values("pk")
        return qs.filter(ticket_id__in=visible_tickets, is_internal_note=False)

    def get_serializer_class(self):
        return make_model_serializer(SupportMessage, read_only=("id", "created_at", "updated_at", "sender", "is_internal_note"))

    def perform_create(self, serializer):
        ticket = serializer.validated_data["ticket"]
        is_support_staff = is_iwacu_super_admin(self.request.user) or user_has_platform_permission(self.request.user, "platform.support.manage")
        membership = selected_membership(self.request)
        can_manage_tenant_ticket = bool(
            membership
            and ticket.supermarket_id == membership.supermarket_id
            and membership_has_permission(membership, "support.view")
        )
        if ticket.user_id != self.request.user.pk and not is_support_staff and not can_manage_tenant_ticket:
            raise PermissionDenied("You cannot add a message to this ticket.")
        from support.services import add_ticket_message
        message = add_ticket_message(
            ticket=ticket,
            sender=self.request.user,
            message=serializer.validated_data["message"],
            internal_note=False,
        )
        serializer.instance = message


# ---------------------------------------------------------------------------
# Audit and platform read APIs
# ---------------------------------------------------------------------------
class AuditLogViewSet(viewsets.ReadOnlyModelViewSet):
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        if not (is_iwacu_super_admin(self.request.user) or user_has_platform_permission(self.request.user, "platform.audit.view")):
            return AuditLog.objects.none()
        qs = AuditLog.objects.select_related("actor", "supermarket")
        action_name = self.request.query_params.get("action")
        scope = self.request.query_params.get("scope")
        actor_id = self.request.query_params.get("actor")
        if action_name:
            qs = qs.filter(action=action_name)
        if scope:
            qs = qs.filter(scope=scope)
        if actor_id:
            qs = qs.filter(actor_id=actor_id)
        return qs

    def get_serializer_class(self):
        return make_model_serializer(AuditLog, read_only=("id", "created_at", "updated_at", "actor", "actor_email", "supermarket", "scope", "action", "target_type", "target_id", "details", "ip_address", "user_agent"))


class PermissionCatalogueViewSet(viewsets.ReadOnlyModelViewSet):
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        qs = AccessPermission.objects.filter(is_active=True)
        scope = self.request.query_params.get("scope")
        if scope in {AccessPermission.Scope.PLATFORM, AccessPermission.Scope.SUPERMARKET}:
            qs = qs.filter(scope=scope)
        return qs

    def get_serializer_class(self):
        return make_model_serializer(AccessPermission, read_only=("id", "created_at", "updated_at"))
