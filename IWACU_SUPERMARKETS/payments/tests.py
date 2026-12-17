from decimal import Decimal
from django.test import TestCase
from accounts.models import User
from supermarkets.models import Supermarket, Branch
from catalog.models import ProductCategory, UnitOfMeasure, Product, ProductVariant, TenantProduct, BranchListing
from marketplace.models import ShoppingCart, CartItem
from marketplace.services import create_checkout_from_cart
from payments.models import PaymentMethod, Payment
from payments.services import mark_payment_succeeded


class PaymentTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(email="payment-buyer@example.com", password="TestPassword123!")
        market = Supermarket.objects.create(business_name="Payment Market", slug="payment-market", status=Supermarket.Status.ACTIVE)
        branch = Branch.objects.create(supermarket=market, branch_name="Main", branch_code="MAIN")
        category = ProductCategory.objects.create(name="Bakery", slug="bakery")
        unit = UnitOfMeasure.objects.create(name="Piece", abbreviation="pc")
        product = Product.objects.create(category=category, name="Bread", slug="bread")
        variant = ProductVariant.objects.create(product=product, unit=unit)
        tenant_product = TenantProduct.objects.create(supermarket=market, variant=variant)
        listing = BranchListing.objects.create(tenant_product=tenant_product, branch=branch, selling_price=Decimal("1000"))
        from inventory.models import InventoryLocation, StockBalance
        location = InventoryLocation.objects.create(branch=branch, name="Main", code="MAIN", is_default=True)
        StockBalance.objects.create(listing=listing, location=location, quantity_on_hand=Decimal("5"))
        cart = ShoppingCart.objects.create(user=self.user)
        CartItem.objects.create(cart=cart, listing=listing, quantity=1)
        self.checkout = create_checkout_from_cart(customer=self.user, cart=cart)
        self.method = PaymentMethod.objects.create(name="Mobile Money", method_type=PaymentMethod.MethodType.MOBILE_MONEY)

    def test_successful_checkout_payment_allocates_order(self):
        payment = Payment.objects.create(checkout=self.checkout, method=self.method, amount=self.checkout.total_amount)
        mark_payment_succeeded(payment, provider_reference="TEST-REF-001")
        self.checkout.refresh_from_db()
        self.assertEqual(self.checkout.status, "paid")
        self.assertEqual(payment.allocations.count(), 1)
