from collections import defaultdict
from decimal import Decimal, ROUND_HALF_UP
from uuid import uuid4
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone
from marketplace.models import ShoppingCart, MarketplaceCheckout, Order, OrderItem, OrderStatusHistory
from inventory.models import StockBalance, StockReservation
from inventory.services import release_reservation
from inventory.services import reserve_stock
from inventory.models import InventoryLocation

CENT = Decimal("0.01")
def money(value):
    return Decimal(value).quantize(CENT, rounding=ROUND_HALF_UP)


@transaction.atomic
def create_checkout_from_cart(*, customer, cart, delivery_fee_by_branch=None, idempotency_key="", customer_note=""):
    if not customer.is_authenticated or not customer.is_active:
        raise PermissionDenied("An active customer account is required.")

    # Check idempotency before checking the cart status. A successful first
    # checkout converts the cart, but a retry with the same key must return
    # the original checkout rather than attempting to check out the cart again.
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
    for cart_item in cart.items.select_related("listing__branch", "listing__tenant_product__supermarket", "listing__tenant_product__variant__product"):
        listing = cart_item.listing
        if not listing.is_active or not listing.online_available or listing.tenant_product.status != "active":
            raise ValidationError(f"{listing} is not currently available online.")
        if listing.tenant_product.supermarket.status != "active" or listing.branch.status != "active":
            raise ValidationError("A selected supermarket or branch is not currently active.")
        grouped[listing.branch_id].append(cart_item)
    fees = delivery_fee_by_branch or {}
    subtotal = Decimal("0")
    for items in grouped.values():
        for item in items:
            subtotal += money(item.quantity * item.listing.selling_price)
    delivery_total = sum((money(fees.get(str(branch_id), fees.get(branch_id, 0))) for branch_id in grouped), Decimal("0"))
    checkout_total = money(subtotal + delivery_total)
    checkout = MarketplaceCheckout.objects.create(
        checkout_number=f"IW-{timezone.now():%Y%m%d}-{uuid4().hex[:10].upper()}",
        customer=customer, cart=cart, status=MarketplaceCheckout.Status.PENDING_PAYMENT,
        currency=cart.currency, subtotal=subtotal, delivery_amount=delivery_total,
        total_amount=checkout_total, idempotency_key=idempotency_key,
    )
    for branch_id, cart_items in grouped.items():
        first = cart_items[0].listing
        branch = first.branch
        supermarket = first.tenant_product.supermarket
        order_subtotal = Decimal("0")
        order_items = []
        order = Order.objects.create(
            checkout=checkout, supermarket=supermarket, branch=branch,
            customer=customer,
            order_number=f"ORD-{timezone.now():%Y%m%d}-{uuid4().hex[:10].upper()}",
            source=Order.Source.MARKETPLACE, status=Order.Status.PENDING,
            currency=first.currency,
            delivery_fee=money(fees.get(str(branch_id), fees.get(branch_id, 0))),
            customer_note=customer_note,
        )
        for cart_item in cart_items:
            listing = cart_item.listing
            line_total = money(cart_item.quantity * listing.selling_price)
            order_subtotal += line_total
            variant = listing.tenant_product.variant
            order_item = OrderItem.objects.create(
                order=order, listing=listing, variant=variant,
                product_name_snapshot=variant.product.name,
                variant_name_snapshot=variant.variant_name,
                sku_snapshot=listing.tenant_product.seller_sku,
                barcode_snapshot=variant.barcode or "",
                quantity=cart_item.quantity, unit_price=listing.selling_price,
                line_total=line_total,
            )
            order_items.append(order_item)
        order.subtotal = money(order_subtotal)
        order.total_amount = money(order_subtotal + order.delivery_fee)
        order.save(update_fields=["subtotal", "total_amount", "updated_at"])
        OrderStatusHistory.objects.create(order=order, old_status="", new_status=Order.Status.PENDING, changed_by=customer, note="Marketplace order created.")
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
