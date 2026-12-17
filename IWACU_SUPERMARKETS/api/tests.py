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
