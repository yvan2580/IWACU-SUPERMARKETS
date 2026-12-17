from decimal import Decimal
from django.test import TestCase
from django.core.exceptions import ValidationError
from accounts.models import User
from supermarkets.models import Supermarket, Branch
from catalog.models import ProductCategory, UnitOfMeasure, Product, ProductVariant, TenantProduct, BranchListing
from inventory.models import InventoryLocation, StockBalance, StockMovement
from inventory.services import apply_stock_movement


class InventoryTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(email="stock@example.com", password="TestPassword123!")
        self.supermarket = Supermarket.objects.create(business_name="Stock Market", slug="stock-market", status=Supermarket.Status.ACTIVE)
        self.branch = Branch.objects.create(supermarket=self.supermarket, branch_name="Main", branch_code="MAIN")
        category = ProductCategory.objects.create(name="Food", slug="food")
        unit = UnitOfMeasure.objects.create(name="Piece", abbreviation="pc")
        product = Product.objects.create(category=category, name="Beans", slug="beans", status=Product.Status.ACTIVE)
        variant = ProductVariant.objects.create(product=product, unit=unit)
        tenant_product = TenantProduct.objects.create(supermarket=self.supermarket, variant=variant)
        self.listing = BranchListing.objects.create(tenant_product=tenant_product, branch=self.branch, selling_price=Decimal("1000"))
        self.location = InventoryLocation.objects.create(branch=self.branch, name="Main store", code="MAIN", is_default=True)
        self.balance = StockBalance.objects.create(listing=self.listing, location=self.location, quantity_on_hand=Decimal("10"))

    def test_stock_movement_updates_balance_and_history(self):
        movement = apply_stock_movement(
            listing=self.listing, location=self.location,
            quantity_delta=Decimal("-3"), movement_type=StockMovement.MovementType.SALE,
            performed_by=self.user,
        )
        self.balance.refresh_from_db()
        self.assertEqual(self.balance.quantity_on_hand, Decimal("7"))
        self.assertEqual(movement.quantity_delta, Decimal("-3"))

    def test_stock_cannot_become_negative(self):
        with self.assertRaises(ValidationError):
            apply_stock_movement(
                listing=self.listing, location=self.location,
                quantity_delta=Decimal("-11"), movement_type=StockMovement.MovementType.SALE,
            )
        self.balance.refresh_from_db()
        self.assertEqual(self.balance.quantity_on_hand, Decimal("10"))
