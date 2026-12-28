from decimal import Decimal
from django.test import TestCase
from accounts.models import User
from supermarkets.models import Supermarket, Branch
from catalog.models import ProductCategory, UnitOfMeasure, Product, ProductVariant, TenantProduct, BranchListing
from inventory.models import InventoryLocation, StockBalance, StockReservation
from marketplace.models import ShoppingCart, CartItem, MarketplaceCheckout, Order, Coupon, CouponRedemption
from marketplace.services import create_checkout_from_cart, change_order_status


class MarketplaceCheckoutTests(TestCase):
    def setUp(self):
        self.customer = User.objects.create_user(email="buyer@example.com", password="TestPassword123!")
        self.market = Supermarket.objects.create(business_name="Multi Branch Market", slug="multi-branch-market", status=Supermarket.Status.ACTIVE)
        self.branch_a = Branch.objects.create(supermarket=self.market, branch_name="Kigali", branch_code="KGL")
        self.branch_b = Branch.objects.create(supermarket=self.market, branch_name="Huye", branch_code="HUY")
        category = ProductCategory.objects.create(name="Staples", slug="staples")
        unit = UnitOfMeasure.objects.create(name="Piece", abbreviation="pc")
        product = Product.objects.create(category=category, name="Oil", slug="oil", status=Product.Status.ACTIVE)
        variant = ProductVariant.objects.create(product=product, unit=unit, variant_name="1 litre")
        tenant_product = TenantProduct.objects.create(supermarket=self.market, variant=variant, seller_sku="OIL-1L")
        self.listing_a = BranchListing.objects.create(tenant_product=tenant_product, branch=self.branch_a, selling_price=Decimal("3000"))
        self.listing_b = BranchListing.objects.create(tenant_product=tenant_product, branch=self.branch_b, selling_price=Decimal("3200"))
        self.location_a = InventoryLocation.objects.create(branch=self.branch_a, name="Store", code="STORE", is_default=True)
        self.location_b = InventoryLocation.objects.create(branch=self.branch_b, name="Store", code="STORE", is_default=True)
        StockBalance.objects.create(listing=self.listing_a, location=self.location_a, quantity_on_hand=Decimal("10"))
        StockBalance.objects.create(listing=self.listing_b, location=self.location_b, quantity_on_hand=Decimal("10"))
        self.cart = ShoppingCart.objects.create(user=self.customer)
        CartItem.objects.create(cart=self.cart, listing=self.listing_a, quantity=2)
        CartItem.objects.create(cart=self.cart, listing=self.listing_b, quantity=1)

    def test_checkout_splits_orders_by_branch(self):
        checkout = create_checkout_from_cart(customer=self.customer, cart=self.cart, idempotency_key="checkout-test-1")
        self.assertEqual(checkout.orders.count(), 2)
        self.assertEqual(checkout.status, MarketplaceCheckout.Status.PENDING_PAYMENT)
        self.assertEqual(checkout.total_amount, Decimal("9200.00"))
        self.assertEqual(StockReservation.objects.count(), 2)
        self.cart.refresh_from_db()
        self.assertEqual(self.cart.status, ShoppingCart.Status.CONVERTED)

    def test_idempotency_key_returns_existing_checkout(self):
        first = create_checkout_from_cart(customer=self.customer, cart=self.cart, idempotency_key="once-only")
        second = create_checkout_from_cart(customer=self.customer, cart=self.cart, idempotency_key="once-only")
        self.assertEqual(first.pk, second.pk)
    def test_cancelled_order_releases_reserved_stock(self):
        checkout = create_checkout_from_cart(
            customer=self.customer,
            cart=self.cart,
            idempotency_key="cancel-stock-test",
        )
        order = checkout.orders.get(branch=self.branch_a)

        change_order_status(
            order=order,
            new_status=Order.Status.CANCELLED,
            actor=self.customer,
            note="Customer cancelled before fulfilment.",
        )

        reservations = StockReservation.objects.filter(order_item__order=order)
        self.assertEqual(reservations.count(), 1)
        self.assertTrue(all(r.status == StockReservation.Status.RELEASED for r in reservations))

        balance = StockBalance.objects.get(listing=self.listing_a, location=self.location_a)
        self.assertEqual(balance.quantity_on_hand, Decimal("10"))
        self.assertEqual(balance.reserved_quantity, Decimal("0"))

    def test_checkout_applies_coupon_and_distributes_discount(self):
        coupon = Coupon.objects.create(
            code="SAVE10",
            discount_type=Coupon.DiscountType.PERCENT,
            discount_value=Decimal("10.00"),
            maximum_discount=Decimal("500.00"),
            per_user_limit=1,
        )
        checkout = create_checkout_from_cart(
            customer=self.customer,
            cart=self.cart,
            idempotency_key="coupon-checkout-1",
            coupon_code="SAVE10",
        )
        self.assertEqual(checkout.discount_amount, Decimal("500.00"))
        self.assertEqual(checkout.total_amount, Decimal("8700.00"))
        self.assertEqual(
            sum((order.discount_amount for order in checkout.orders.all()), Decimal("0.00")),
            Decimal("500.00"),
        )
        self.assertEqual(CouponRedemption.objects.filter(coupon=coupon, user=self.customer).count(), 1)

    def test_coupon_cannot_be_redeemed_twice_by_same_customer(self):
        coupon = Coupon.objects.create(
            code="ONCE",
            discount_type=Coupon.DiscountType.FIXED,
            discount_value=Decimal("100.00"),
            per_user_limit=1,
        )
        first = create_checkout_from_cart(
            customer=self.customer,
            cart=self.cart,
            idempotency_key="coupon-once-1",
            coupon_code="ONCE",
        )
        # A fresh cart is required for another checkout.
        second_cart = ShoppingCart.objects.create(user=self.customer)
        CartItem.objects.create(cart=second_cart, listing=self.listing_a, quantity=1)
        with self.assertRaises(Exception):
            create_checkout_from_cart(
                customer=self.customer,
                cart=second_cart,
                idempotency_key="coupon-once-2",
                coupon_code="ONCE",
            )
