from decimal import Decimal
from django.test import TestCase
from rest_framework.test import APIClient
from accounts.models import User
from supermarkets.models import Supermarket, Branch
from catalog.models import ProductCategory, UnitOfMeasure, Product, ProductVariant, TenantProduct, BranchListing
from inventory.models import InventoryLocation, StockBalance


class ApiV1IntegrationTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.market = Supermarket.objects.create(
            business_name="Kigali Fresh", slug="kigali-fresh", status=Supermarket.Status.ACTIVE
        )
        self.branch = Branch.objects.create(
            supermarket=self.market, branch_name="Kimironko", branch_code="KIM", status=Branch.Status.ACTIVE
        )
        category = ProductCategory.objects.create(name="Produce", slug="produce")
        unit = UnitOfMeasure.objects.create(name="Kilogram", abbreviation="kg")
        product = Product.objects.create(category=category, name="Avocados", slug="avocados", status=Product.Status.ACTIVE)
        variant = ProductVariant.objects.create(product=product, unit=unit, variant_name="1 kg")
        tp = TenantProduct.objects.create(supermarket=self.market, variant=variant, seller_sku="AVO-1KG")
        self.listing = BranchListing.objects.create(
            tenant_product=tp, branch=self.branch, selling_price=Decimal("1500.00")
        )
        loc = InventoryLocation.objects.create(branch=self.branch, name="Main", code="MAIN", is_default=True)
        StockBalance.objects.create(listing=self.listing, location=loc, quantity_on_hand=Decimal("20.000"))

    def test_cors_preflight_allows_local_frontend(self):
        res = self.client.options(
            "/api/v1/listings/",
            HTTP_ORIGIN="http://127.0.0.1:5500",
            HTTP_ACCESS_CONTROL_REQUEST_METHOD="POST",
            HTTP_ACCESS_CONTROL_REQUEST_HEADERS="Authorization, Content-Type, Idempotency-Key",
        )
        self.assertEqual(res.status_code, 204)
        self.assertEqual(res["Access-Control-Allow-Origin"], "http://127.0.0.1:5500")
        self.assertIn("Authorization", res["Access-Control-Allow-Headers"])

    def test_full_customer_cart_checkout_address_logout_flow(self):
        reg = self.client.post("/api/v1/auth/register/", {
            "email": "aline@example.com",
            "password": "A-strong-password-123!",
            "first_name": "Aline",
            "last_name": "Example",
            "phone_number": "+250780000000",
        }, format="json")
        self.assertEqual(reg.status_code, 201)

        login = self.client.post("/api/v1/auth/login/", {
            "email": "aline@example.com",
            "password": "A-strong-password-123!",
            "device_name": "Test browser",
        }, format="json")
        self.assertEqual(login.status_code, 200)
        token = login.data["token"]
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")

        me = self.client.get("/api/v1/auth/me/")
        self.assertEqual(me.status_code, 200)
        self.assertEqual(me.data["user"]["email"], "aline@example.com")

        added = self.client.post("/api/v1/cart/", {"listing": str(self.listing.id), "quantity": "2"}, format="json")
        self.assertEqual(added.status_code, 201)
        item_id = added.data["items"][0]["id"]

        patched = self.client.patch(f"/api/v1/cart/items/{item_id}/", {"quantity": "3"}, format="json")
        self.assertEqual(patched.status_code, 200)
        self.assertEqual(Decimal(patched.data["items"][0]["quantity"]), Decimal("3"))

        addr = self.client.post("/api/v1/addresses/", {
            "label": "Home",
            "recipient_name": "Aline Example",
            "phone_number": "+250780000000",
            "address_type": "delivery",
            "district": "Gasabo",
            "sector": "Kimironko",
            "is_default": True,
        }, format="json")
        self.assertEqual(addr.status_code, 201)

        chk = self.client.post(
            "/api/v1/checkout/",
            {"customer_note": "Call on arrival"},
            format="json",
            HTTP_IDEMPOTENCY_KEY="idem-key-123",
        )
        self.assertEqual(chk.status_code, 201)
        self.assertEqual(Decimal(chk.data["total_amount"]), Decimal("4500.00"))
        self.assertEqual(len(chk.data["orders"]), 1)

        orders = self.client.get("/api/v1/orders/")
        self.assertEqual(orders.status_code, 200)
        self.assertEqual(orders.data["count"], 1)

        out = self.client.post("/api/v1/auth/logout/")
        self.assertEqual(out.status_code, 204)

        me_after = self.client.get("/api/v1/auth/me/")
        self.assertEqual(me_after.status_code, 401)


class ExtendedDomainApiTests(TestCase):
    """Integration checks for tenant scoping and newly exposed domain APIs."""

    def setUp(self):
        from access_control.models import Role, AccessPermission, RolePermission, MembershipRole
        self.client = APIClient()
        self.user = User.objects.create_user(
            email="manager.api@example.com",
            password="Strong-Manager-Password-123!",
            first_name="Manager",
            last_name="API",
        )
        self.market = Supermarket.objects.create(
            business_name="Tenant API Market",
            slug="tenant-api-market",
            status=Supermarket.Status.ACTIVE,
        )
        self.branch = Branch.objects.create(
            supermarket=self.market,
            branch_name="Main Branch",
            branch_code="MAIN",
            status=Branch.Status.ACTIVE,
        )
        self.membership = __import__("supermarkets.models", fromlist=["TenantMembership"]).TenantMembership.objects.create(
            user=self.user,
            supermarket=self.market,
            status="active",
        )
        self.role = Role.objects.create(
            supermarket=self.market,
            name="API Manager",
            code="api-manager",
            scope=Role.Scope.SUPERMARKET,
        )
        for code in ["inventory.view", "inventory.adjust", "employees.view", "employees.create", "employees.update", "roles.manage", "listings.manage", "pricing.manage", "procurement.view", "procurement.manage"]:
            permission, _ = AccessPermission.objects.get_or_create(
                code=code,
                defaults={"name": code, "module": "Test", "scope": AccessPermission.Scope.SUPERMARKET},
            )
            RolePermission.objects.get_or_create(role=self.role, permission=permission)
        MembershipRole.objects.create(membership=self.membership, role=self.role, is_active=True)
        self.client.force_authenticate(user=self.user)
        self.client.credentials(HTTP_X_SUPERMARKET_MEMBERSHIP=str(self.membership.pk))

    def test_tenant_department_endpoint_is_scoped_to_selected_membership(self):
        from supermarkets.models import Department
        other = Supermarket.objects.create(
            business_name="Other Tenant",
            slug="other-tenant-api",
            status=Supermarket.Status.ACTIVE,
        )
        Department.objects.create(supermarket=self.market, name="Sales")
        Department.objects.create(supermarket=other, name="Private Finance")

        response = self.client.get("/api/v1/business/departments/")

        self.assertEqual(response.status_code, 200)
        results = response.data["results"]
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["name"], "Sales")

    def test_inventory_stock_movement_endpoint_updates_balance(self):
        from decimal import Decimal
        from catalog.models import ProductCategory, UnitOfMeasure, Product, ProductVariant, TenantProduct, BranchListing
        from inventory.models import InventoryLocation, StockBalance

        category = ProductCategory.objects.create(name="Test Goods", slug="test-goods")
        unit = UnitOfMeasure.objects.create(name="Piece", abbreviation="pc")
        product = Product.objects.create(category=category, name="Test Item", slug="test-item", status=Product.Status.ACTIVE)
        variant = ProductVariant.objects.create(product=product, unit=unit, variant_name="Single")
        tenant_product = TenantProduct.objects.create(supermarket=self.market, variant=variant, seller_sku="TEST-001")
        listing = BranchListing.objects.create(tenant_product=tenant_product, branch=self.branch, selling_price=Decimal("100.00"))
        location = InventoryLocation.objects.create(branch=self.branch, name="Main Store", code="MAIN", is_default=True)
        balance = StockBalance.objects.create(listing=listing, location=location, quantity_on_hand=Decimal("10.000"))

        response = self.client.post("/api/v1/inventory/stock-movements/create/", {
            "listing": str(listing.pk),
            "location": str(location.pk),
            "quantity_delta": "-2",
            "movement_type": "adjustment_out",
            "notes": "API test adjustment",
        }, format="json")

        self.assertEqual(response.status_code, 201, response.data)
        balance.refresh_from_db()
        self.assertEqual(balance.quantity_on_hand, Decimal("8.000"))

    def test_stock_movement_rejects_a_location_from_another_tenant(self):
        from catalog.models import ProductCategory, UnitOfMeasure, Product, ProductVariant, TenantProduct, BranchListing
        from inventory.models import InventoryLocation
        other = Supermarket.objects.create(business_name="Other Stock Market", slug="other-stock-market", status=Supermarket.Status.ACTIVE)
        other_branch = Branch.objects.create(supermarket=other, branch_name="Other Branch", branch_code="OTH", status=Branch.Status.ACTIVE)
        category = ProductCategory.objects.create(name="Test Category", slug="test-category")
        unit = UnitOfMeasure.objects.create(name="Box", abbreviation="box")
        product = Product.objects.create(category=category, name="Box Item", slug="box-item", status=Product.Status.ACTIVE)
        variant = ProductVariant.objects.create(product=product, unit=unit, variant_name="One box")
        tp = TenantProduct.objects.create(supermarket=other, variant=variant, seller_sku="OTHER-001")
        listing = BranchListing.objects.create(tenant_product=tp, branch=other_branch, selling_price="5.00")
        other_location = InventoryLocation.objects.create(branch=other_branch, name="Other Stock", code="OTHER")

        response = self.client.post("/api/v1/inventory/stock-movements/create/", {
            "listing": str(listing.pk),
            "location": str(other_location.pk),
            "quantity_delta": "1",
            "movement_type": "adjustment_in",
        }, format="json")

        self.assertEqual(response.status_code, 400)

    def test_tenant_api_requires_selection_when_user_has_multiple_memberships(self):
        from supermarkets.models import TenantMembership
        other = Supermarket.objects.create(
            business_name="Second Tenant",
            slug="second-tenant-api",
            status=Supermarket.Status.ACTIVE,
        )
        TenantMembership.objects.create(user=self.user, supermarket=other, status="active")
        self.client.credentials()
        response = self.client.get("/api/v1/business/departments/")
        self.assertEqual(response.status_code, 403)

    def test_partner_application_can_be_submitted_by_signed_in_user(self):
        response = self.client.post("/api/v1/platform/applications/", {
            "business_name": "New Partner Store",
            "legal_name": "New Partner Store Ltd",
            "registration_number": "REG-API-001",
            "contact_email": "partner@example.com",
            "contact_phone": "+250780000111",
            "address": "Kigali, Rwanda",
        }, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["status"], "submitted")


    def test_listing_price_change_creates_price_history(self):
        from decimal import Decimal
        from catalog.models import ProductCategory, UnitOfMeasure, Product, ProductVariant, TenantProduct, BranchListing, PriceHistory
        category = ProductCategory.objects.create(name="Price Category", slug="price-category")
        unit = UnitOfMeasure.objects.create(name="Bottle", abbreviation="btl")
        product = Product.objects.create(category=category, name="Price Item", slug="price-item", status=Product.Status.ACTIVE)
        variant = ProductVariant.objects.create(product=product, unit=unit, variant_name="One bottle")
        tenant_product = TenantProduct.objects.create(supermarket=self.market, variant=variant, seller_sku="PRICE-001")
        listing = BranchListing.objects.create(tenant_product=tenant_product, branch=self.branch, selling_price=Decimal("100.00"))

        response = self.client.post(
            f"/api/v1/manage/listings/{listing.pk}/change-price/",
            {"new_price": "125.00", "reason": "Supplier cost increase"},
            format="json",
        )

        self.assertEqual(response.status_code, 200, response.data)
        listing.refresh_from_db()
        self.assertEqual(listing.selling_price, Decimal("125.00"))
        self.assertEqual(PriceHistory.objects.filter(listing=listing).count(), 1)

    def test_purchase_order_item_totals_and_approval_api(self):
        from decimal import Decimal
        from catalog.models import ProductCategory, UnitOfMeasure, Product, ProductVariant
        from procurement.models import Supplier, PurchaseOrder
        category = ProductCategory.objects.create(name="Procurement Category", slug="procurement-category")
        unit = UnitOfMeasure.objects.create(name="Carton", abbreviation="ctn")
        product = Product.objects.create(category=category, name="Procurement Item", slug="procurement-item", status=Product.Status.ACTIVE)
        variant = ProductVariant.objects.create(product=product, unit=unit, variant_name="One carton")
        supplier = Supplier.objects.create(supermarket=self.market, supplier_name="Test Supplier", supplier_code="SUP-API-001", contact_person="Sam", phone="0780000000")

        created = self.client.post("/api/v1/procurement/purchase-orders/", {
            "order_number": "PO-API-001",
            "branch": str(self.branch.pk),
            "supplier": str(supplier.pk),
            "order_date": "2026-12-28",
        }, format="json")
        self.assertEqual(created.status_code, 201, created.data)
        order_id = created.data["id"]

        item = self.client.post("/api/v1/procurement/purchase-order-items/", {
            "purchase_order": order_id,
            "variant": str(variant.pk),
            "quantity_ordered": "4.000",
            "unit_cost": "250.00",
            "tax_rate": "0.00",
        }, format="json")
        self.assertEqual(item.status_code, 201, item.data)

        order = PurchaseOrder.objects.get(pk=order_id)
        self.assertEqual(order.subtotal, Decimal("1000.00"))
        self.assertEqual(order.total_amount, Decimal("1000.00"))

        submitted = self.client.post(f"/api/v1/procurement/purchase-orders/{order_id}/submit/", {}, format="json")
        self.assertEqual(submitted.status_code, 200, submitted.data)
        approved = self.client.post(f"/api/v1/procurement/purchase-orders/{order_id}/approve/", {}, format="json")
        self.assertEqual(approved.status_code, 200, approved.data)
        order.refresh_from_db()
        self.assertEqual(order.status, PurchaseOrder.Status.APPROVED)

    def test_supplier_payment_updates_bill_balance(self):
        from decimal import Decimal
        from procurement.models import Supplier, SupplierBill, SupplierPayment
        supplier = Supplier.objects.create(supermarket=self.market, supplier_name="Payment Supplier", supplier_code="SUP-API-002", contact_person="Pat", phone="0780000001")
        bill = SupplierBill.objects.create(
            supermarket=self.market,
            supplier=supplier,
            bill_number="BILL-API-001",
            bill_date="2026-12-20",
            due_date="2027-01-20",
            total_amount=Decimal("500.00"),
            amount_paid=Decimal("0.00"),
            status=SupplierBill.Status.APPROVED,
        )
        response = self.client.post("/api/v1/procurement/supplier-payments/", {
            "bill": str(bill.pk),
            "amount": "200.00",
            "payment_method": "bank_transfer",
            "paid_at": "2026-12-28T10:00:00Z",
            "reference": "BANK-REF-001",
        }, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        bill.refresh_from_db()
        self.assertEqual(bill.amount_paid, Decimal("200.00"))
        self.assertEqual(bill.status, SupplierBill.Status.PART_PAID)
        self.assertEqual(SupplierPayment.objects.filter(bill=bill).count(), 1)
