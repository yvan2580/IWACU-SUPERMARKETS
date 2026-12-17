from decimal import Decimal
from django.test import TestCase
from accounts.models import User
from supermarkets.models import Supermarket, Branch, TenantMembership, Employee
from catalog.models import ProductCategory, UnitOfMeasure, Product, ProductVariant, TenantProduct, BranchListing
from inventory.models import InventoryLocation, StockBalance
from sales.models import CashRegister, RegisterSession, SaleRecord
from sales.services import create_pos_sale


class POSTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(email="cashier@example.com", password="TestPassword123!")
        self.market = Supermarket.objects.create(business_name="POS Market", slug="pos-market", status=Supermarket.Status.ACTIVE)
        self.branch = Branch.objects.create(supermarket=self.market, branch_name="Main", branch_code="MAIN")
        membership = TenantMembership.objects.create(user=self.user, supermarket=self.market, status=TenantMembership.Status.ACTIVE)
        self.employee = Employee.objects.create(membership=membership, employee_number="POS-EMP-1", hire_date="2026-01-01")
        category = ProductCategory.objects.create(name="Drinks", slug="drinks")
        unit = UnitOfMeasure.objects.create(name="Bottle", abbreviation="btl")
        product = Product.objects.create(category=category, name="Water", slug="water")
        variant = ProductVariant.objects.create(product=product, unit=unit)
        tenant_product = TenantProduct.objects.create(supermarket=self.market, variant=variant)
        self.listing = BranchListing.objects.create(tenant_product=tenant_product, branch=self.branch, selling_price=Decimal("500"))
        self.location = InventoryLocation.objects.create(branch=self.branch, name="Shop", code="SHOP", is_default=True)
        StockBalance.objects.create(listing=self.listing, location=self.location, quantity_on_hand=Decimal("5"))
        register = CashRegister.objects.create(branch=self.branch, name="Till 1", register_code="T1")
        self.session = RegisterSession.objects.create(register=register, opened_by=self.employee, opening_cash=Decimal("10000"))

    def test_pos_sale_creates_order_and_reduces_stock(self):
        sale = create_pos_sale(register_session=self.session, cashier_employee=self.employee, items=[{"listing": self.listing, "quantity": 2}])
        self.assertIsInstance(sale, SaleRecord)
        balance = StockBalance.objects.get(listing=self.listing, location=self.location)
        self.assertEqual(balance.quantity_on_hand, Decimal("3"))
