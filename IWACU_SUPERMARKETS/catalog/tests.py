from decimal import Decimal
from django.test import TestCase
from django.core.exceptions import ValidationError
from accounts.models import User
from supermarkets.models import Supermarket, Branch
from catalog.models import ProductCategory, UnitOfMeasure, Product, ProductVariant, TenantProduct, BranchListing, PriceHistory
from catalog.services import change_listing_price


class CatalogTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(email="catalog@example.com", password="TestPassword123!")
        self.supermarket = Supermarket.objects.create(business_name="Catalog Market", slug="catalog-market", status=Supermarket.Status.ACTIVE)
        self.branch = Branch.objects.create(supermarket=self.supermarket, branch_name="Main", branch_code="MAIN")
        category = ProductCategory.objects.create(name="Groceries", slug="groceries")
        unit = UnitOfMeasure.objects.create(name="Piece", abbreviation="pc")
        product = Product.objects.create(category=category, name="Rice", slug="rice", status=Product.Status.ACTIVE)
        variant = ProductVariant.objects.create(product=product, unit=unit, variant_name="1 kg")
        tenant_product = TenantProduct.objects.create(supermarket=self.supermarket, variant=variant, seller_sku="RICE-1KG")
        self.listing = BranchListing.objects.create(tenant_product=tenant_product, branch=self.branch, selling_price=Decimal("2500.00"))

    def test_price_change_creates_history(self):
        history = change_listing_price(listing=self.listing, new_price="2700.00", changed_by=self.user, reason="Supplier cost changed")
        self.listing.refresh_from_db()
        self.assertEqual(self.listing.selling_price, Decimal("2700.00"))
        self.assertEqual(history.old_price, Decimal("2500.00"))
        self.assertEqual(PriceHistory.objects.count(), 1)

    def test_negative_price_is_rejected(self):
        with self.assertRaises(ValidationError):
            change_listing_price(listing=self.listing, new_price="-1")
