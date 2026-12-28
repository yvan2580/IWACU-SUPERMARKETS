from collections import defaultdict
from decimal import Decimal, ROUND_HALF_UP
from uuid import uuid4
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone
from marketplace.models import ShoppingCart, MarketplaceCheckout, Order, OrderItem, OrderStatusHistory, Coupon, CouponRedemption
from inventory.models import StockBalance, StockReservation
from inventory.services import release_reservation
from inventory.services import reserve_stock
from inventory.models import InventoryLocation

CENT = Decimal("0.01")
def money(value):
    return Decimal(value).quantize(CENT, rounding=ROUND_HALF_UP)


def calculate_coupon_discount(*, customer, coupon_code, subtotal, lock=False):
    """Validate a coupon for a customer and return (coupon, discount)."""
    from django.utils import timezone

    code = str(coupon_code or "").strip().upper()
    if not code:
        return None, Decimal("0.00")
    qs = Coupon.objects.filter(code__iexact=code, is_active=True)
    if lock:
        qs = qs.select_for_update()
    coupon = qs.first()
    if coupon is None:
        raise ValidationError("Coupon is invalid or inactive.")
    now = timezone.now()
    if coupon.starts_at and coupon.starts_at > now:
        raise ValidationError("Coupon is not active yet.")
    if coupon.expires_at and coupon.expires_at <= now:
        raise ValidationError("Coupon has expired.")
    if coupon.usage_limit is not None and coupon.redemptions.count() >= coupon.usage_limit:
        raise ValidationError("Coupon usage limit has been reached.")
    if coupon.redemptions.filter(user=customer).count() >= coupon.per_user_limit:
        raise ValidationError("You have reached this coupon's per-customer usage limit.")
    if subtotal < coupon.minimum_order_amount:
        raise ValidationError("Cart total does not meet the coupon minimum order amount.")
    if coupon.discount_type == Coupon.DiscountType.PERCENT:
        discount = money(subtotal * coupon.discount_value / Decimal("100"))
    else:
        discount = money(coupon.discount_value)
    if coupon.maximum_discount is not None:
        discount = min(discount, coupon.maximum_discount)
    return coupon, min(discount, subtotal)


@transaction.atomic
def create_checkout_from_cart(*, customer, cart, delivery_fee_by_branch=None, idempotency_key="", customer_note="", coupon_code=""):
    if not customer.is_authenticated or not customer.is_active:
        raise PermissionDenied("An active customer account is required.")

    # Check idempotency before checking the cart status. A retry with the same
    # key returns the first checkout even though that checkout converted the cart.
    if idempotency_key:
        existing = MarketplaceCheckout.objects.filter(
            customer=customer,
            idempotency_key=idempotency_key,
        ).first()
        if existing:
            return existing

    cart = ShoppingCart.objects.select_for_update().prefetch_related(
        "items__listing__tenant_product__variant__product",
        "items__listing__tenant_product__variant__unit",
    ).get(pk=cart.pk)
    if cart.user_id != customer.pk:
        raise PermissionDenied("You cannot check out another user's cart.")
    if cart.status != ShoppingCart.Status.ACTIVE:
        raise ValidationError("Only an active shopping cart can be checked out.")
    if not cart.items.exists():
        raise ValidationError("Your shopping cart is empty.")

    grouped = defaultdict(list)
    for cart_item in cart.items.select_related(
        "listing__branch",
        "listing__tenant_product__supermarket",
        "listing__tenant_product__variant__product",
    ):
        listing = cart_item.listing
        if not listing.is_active or not listing.online_available or listing.tenant_product.status != "active":
            raise ValidationError(f"{listing} is not currently available online.")
        if listing.tenant_product.supermarket.status != "active" or listing.branch.status != "active":
            raise ValidationError("A selected supermarket or branch is not currently active.")
        grouped[listing.branch_id].append(cart_item)

    fees = delivery_fee_by_branch or {}
    branch_subtotals = {}
    for branch_id, items in grouped.items():
        branch_subtotals[branch_id] = sum(
            (money(item.quantity * item.listing.selling_price) for item in items),
            Decimal("0.00"),
        )
    subtotal = sum(branch_subtotals.values(), Decimal("0.00"))
    delivery_total = sum(
        (money(fees.get(str(branch_id), fees.get(branch_id, 0))) for branch_id in grouped),
        Decimal("0.00"),
    )

    coupon, discount_total = calculate_coupon_discount(
        customer=customer,
        coupon_code=coupon_code,
        subtotal=subtotal,
        lock=bool(coupon_code),
    )

    # Allocate the discount proportionally to each supermarket order. The last
    # order receives the rounding remainder so allocations sum exactly.
    discount_by_branch = {}
    remaining_discount = discount_total
    branch_ids = list(grouped)
    for index, branch_id in enumerate(branch_ids):
        if index == len(branch_ids) - 1:
            allocation = remaining_discount
        elif subtotal > 0:
            allocation = money(discount_total * branch_subtotals[branch_id] / subtotal)
            allocation = min(allocation, remaining_discount, branch_subtotals[branch_id])
        else:
            allocation = Decimal("0.00")
        discount_by_branch[branch_id] = allocation
        remaining_discount -= allocation

    checkout_total = money(subtotal - discount_total + delivery_total)
    checkout = MarketplaceCheckout.objects.create(
        checkout_number=f"IW-{timezone.now():%Y%m%d}-{uuid4().hex[:10].upper()}",
        customer=customer,
        cart=cart,
        status=MarketplaceCheckout.Status.PENDING_PAYMENT,
        currency=cart.currency,
        subtotal=subtotal,
        discount_amount=discount_total,
        delivery_amount=delivery_total,
        total_amount=checkout_total,
        coupon_code=coupon.code if coupon else "",
        idempotency_key=idempotency_key,
    )

    for branch_id, cart_items in grouped.items():
        first = cart_items[0].listing
        branch = first.branch
        supermarket = first.tenant_product.supermarket
        order_subtotal = branch_subtotals[branch_id]
        order_discount = discount_by_branch[branch_id]
        delivery_fee = money(fees.get(str(branch_id), fees.get(branch_id, 0)))
        order = Order.objects.create(
            checkout=checkout,
            supermarket=supermarket,
            branch=branch,
            customer=customer,
            order_number=f"ORD-{timezone.now():%Y%m%d}-{uuid4().hex[:10].upper()}",
            source=Order.Source.MARKETPLACE,
            status=Order.Status.PENDING,
            currency=first.currency,
            delivery_fee=delivery_fee,
            discount_amount=order_discount,
            customer_note=customer_note,
        )
        order_items = []
        for cart_item in cart_items:
            listing = cart_item.listing
            line_total = money(cart_item.quantity * listing.selling_price)
            variant = listing.tenant_product.variant
            order_item = OrderItem.objects.create(
                order=order,
                listing=listing,
                variant=variant,
                product_name_snapshot=variant.product.name,
                variant_name_snapshot=variant.variant_name,
                sku_snapshot=listing.tenant_product.seller_sku,
                barcode_snapshot=variant.barcode or "",
                quantity=cart_item.quantity,
                unit_price=listing.selling_price,
                line_total=line_total,
            )
            order_items.append(order_item)

        # Discount per line is proportional to the line's gross total.
        remaining_line_discount = order_discount
        for index, order_item in enumerate(order_items):
            if index == len(order_items) - 1:
                line_discount = remaining_line_discount
            elif order_subtotal > 0:
                line_discount = min(
                    money(order_discount * order_item.line_total / order_subtotal),
                    remaining_line_discount,
                )
            else:
                line_discount = Decimal("0.00")
            order_item.discount_amount = line_discount
            order_item.save(update_fields=["discount_amount", "updated_at"])
            remaining_line_discount -= line_discount

        order.subtotal = order_subtotal
        order.total_amount = money(order_subtotal - order_discount + delivery_fee)
        order.save(update_fields=["subtotal", "total_amount", "updated_at"])
        OrderStatusHistory.objects.create(
            order=order,
            old_status="",
            new_status=Order.Status.PENDING,
            changed_by=customer,
            note="Marketplace order created.",
        )

        # Reserve stock atomically for every order item; fail checkout if there
        # is not enough available stock at the selected branch.
        for order_item in order_items:
            remaining = order_item.quantity
            balances = StockBalance.objects.filter(
                listing=order_item.listing,
                location__branch=branch,
                location__is_active=True,
            ).select_related("location").order_by("-location__is_default", "location__name")
            for balance in balances:
                available = balance.available_quantity
                if available <= 0:
                    continue
                allocate = min(remaining, available)
                reserve_stock(order_item=order_item, location=balance.location, quantity=allocate)
                remaining -= allocate
                if remaining <= 0:
                    break
            if remaining > 0:
                raise ValidationError(
                    f"Insufficient stock for {order_item.product_name_snapshot}; short by {remaining}."
                )

    if coupon is not None:
        CouponRedemption.objects.create(
            coupon=coupon,
            user=customer,
            checkout=checkout,
            discount_amount=discount_total,
        )

    cart.status = ShoppingCart.Status.CONVERTED
    cart.save(update_fields=["status", "updated_at"])
    return checkout


@transaction.atomic
def change_order_status(*, order, new_status, actor=None, note=""):
    order = Order.objects.select_for_update().get(pk=order.pk)
    valid = {choice[0] for choice in Order.Status.choices}
    if new_status not in valid:
        raise ValidationError("Unknown order status.")
    old_status = order.status
    allowed = {
        Order.Status.PENDING: {Order.Status.ACCEPTED, Order.Status.REJECTED, Order.Status.CANCELLED},
        Order.Status.ACCEPTED: {Order.Status.PROCESSING, Order.Status.CANCELLED},
        Order.Status.PROCESSING: {Order.Status.READY, Order.Status.CANCELLED},
        Order.Status.READY: {Order.Status.DISPATCHED, Order.Status.DELIVERED, Order.Status.COMPLETED},
        Order.Status.DISPATCHED: {Order.Status.DELIVERED},
        Order.Status.DELIVERED: {Order.Status.COMPLETED},
    }
    if new_status == old_status:
        return order
    if new_status not in allowed.get(old_status, set()):
        raise ValidationError(f"Order cannot move from {old_status} to {new_status}.")
    order.status = new_status
    if new_status == Order.Status.ACCEPTED:
        order.accepted_at = timezone.now()
    if new_status in {Order.Status.COMPLETED, Order.Status.DELIVERED}:
        order.completed_at = timezone.now()
    order.save(update_fields=["status", "accepted_at", "completed_at", "updated_at"])
    OrderStatusHistory.objects.create(order=order, old_status=old_status, new_status=new_status, changed_by=actor, note=note)

    if new_status in {Order.Status.CANCELLED, Order.Status.REJECTED}:
        active_reservations = StockReservation.objects.filter(
            order_item__order=order, status=StockReservation.Status.ACTIVE
        ).select_related("order_item", "listing", "location")
        for reservation in active_reservations:
            release_reservation(reservation, commit=False, performed_by=actor)

    return order
