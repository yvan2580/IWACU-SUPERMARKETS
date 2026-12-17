from decimal import Decimal
from datetime import date
from django.test import TestCase
from accounts.models import User
from supermarkets.models import Supermarket, Branch
from catalog.models import ProductCategory, UnitOfMeasure, Product, ProductVariant, TenantProduct, BranchListing
from inventory.models import InventoryLocation, StockBalance
from procurement.models import Supplier, PurchaseOrder, PurchaseOrderItem, GoodsReceipt, GoodsReceiptItem
from procurement.services import post_goods_receipt


class GoodsReceiptTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(email="buyer-proc@example.com", password="TestPassword123!")
        self.market = Supermarket.objects.create(business_name="Procurement Market", slug="procurement-market")
        self.branch = Branch.objects.create(supermarket=self.market, branch_name="Main", branch_code="MAIN")
        category = ProductCategory.objects.create(name="Pantry", slug="pantry")
        unit = UnitOfMeasure.objects.create(name="Piece", abbreviation="pc")
        product = Product.objects.create(category=category, name="Sugar", slug="sugar")
        self.variant = ProductVariant.objects.create(product=product, unit=unit)
        tenant_product = TenantProduct.objects.create(supermarket=self.market, variant=self.variant)
        self.listing = BranchListing.objects.create(tenant_product=tenant_product, branch=self.branch, selling_price=Decimal("1500"))
        self.location = InventoryLocation.objects.create(branch=self.branch, name="Store", code="STORE", is_default=True)
        self.supplier = Supplier.objects.create(supermarket=self.market, supplier_name="Supplier One", supplier_code="SUP1")
        self.po = PurchaseOrder.objects.create(supermarket=self.market, branch=self.branch, supplier=self.supplier, order_number="PO-001", order_date=date(2026, 12, 1), requested_by=self.user)
        self.po_item = PurchaseOrderItem.objects.create(purchase_order=self.po, variant=self.variant, quantity_ordered=Decimal("20"), unit_cost=Decimal("900"))
        self.receipt = GoodsReceipt.objects.create(purchase_order=self.po, destination_location=self.location, receipt_number="GR-001", received_at=__import__("django.utils.timezone", fromlist=["now"]).now(), received_by=self.user)
        GoodsReceiptItem.objects.create(receipt=self.receipt, purchase_order_item=self.po_item, quantity_received=Decimal("10"), quantity_rejected=Decimal("2"))

    def test_post_receipt_updates_stock_and_po(self):
        post_goods_receipt(self.receipt, actor=self.user)
        balance = StockBalance.objects.get(listing=self.listing, location=self.location)
        self.assertEqual(balance.quantity_on_hand, Decimal("8"))
        self.po.refresh_from_db()
        self.assertEqual(self.po.status, PurchaseOrder.Status.PARTIAL)
