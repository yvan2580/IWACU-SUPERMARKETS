from decimal import Decimal
from uuid import uuid4
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone
from marketplace.models import Order, OrderItem, OrderStatusHistory
from sales.models import RegisterSession, SaleRecord
from inventory.services import apply_stock_movement, find_default_location


@transaction.atomic
def create_pos_sale(*, register_session, cashier_employee, items, customer=None, note=""):
    session = RegisterSession.objects.select_for_update().select_related("register__branch").get(pk=register_session.pk)
    if session.status != RegisterSession.Status.OPEN:
        raise ValidationError("Register session is not open.")
    if cashier_employee.membership.supermarket_id != session.register.branch.supermarket_id:
        raise PermissionDenied("Cashier does not belong to this supermarket.")
    if not items:
        raise ValidationError("A sale must contain at least one item.")
    branch = session.register.branch
    supermarket = branch.supermarket
    order = Order.objects.create(
        supermarket=supermarket, branch=branch, customer=customer,
        order_number=f"POS-{timezone.now():%Y%m%d}-{uuid4().hex[:10].upper()}",
        source=Order.Source.POS, status=Order.Status.COMPLETED,
        currency=supermarket.default_currency, customer_note=note,
        completed_at=timezone.now(),
    )
    subtotal = Decimal("0")
    location = find_default_location(branch)
    for item in items:
        listing = item["listing"]
        quantity = Decimal(str(item["quantity"]))
        if quantity <= 0:
            raise ValidationError("Sale quantities must be positive.")
        if listing.branch_id != branch.pk or not listing.is_active:
            raise ValidationError("All sale listings must be active and belong to the register branch.")
        unit_price = listing.selling_price
        line_total = (quantity * unit_price).quantize(Decimal("0.01"))
        order_item = OrderItem.objects.create(
            order=order, listing=listing, variant=listing.tenant_product.variant,
            product_name_snapshot=listing.tenant_product.variant.product.name,
            variant_name_snapshot=listing.tenant_product.variant.variant_name,
            sku_snapshot=listing.tenant_product.seller_sku,
            barcode_snapshot=listing.tenant_product.variant.barcode or "",
            quantity=quantity, unit_price=unit_price, line_total=line_total,
        )
        subtotal += line_total
        apply_stock_movement(
            listing=listing, location=location, quantity_delta=-quantity,
            movement_type="sale", performed_by=cashier_employee.membership.user,
            reference_type="pos_order", reference_id=order.pk,
            notes=f"POS sale {order.order_number}",
        )
    order.subtotal = subtotal
    order.total_amount = subtotal
    order.save(update_fields=["subtotal", "total_amount", "updated_at"])
    OrderStatusHistory.objects.create(order=order, old_status="", new_status=Order.Status.COMPLETED, changed_by=cashier_employee.membership.user, note="POS sale completed.")
    sale = SaleRecord.objects.create(
        order=order, register_session=session, cashier=cashier_employee,
        receipt_number=f"RCT-{timezone.now():%Y%m%d}-{uuid4().hex[:10].upper()}",
    )
    return sale


@transaction.atomic
def close_register_session(*, session, closed_by, closing_cash):
    session = RegisterSession.objects.select_for_update().get(pk=session.pk)
    if session.status != RegisterSession.Status.OPEN:
        raise ValidationError("Only open register sessions can be closed.")
    if closed_by.membership.supermarket_id != session.register.branch.supermarket_id:
        raise PermissionDenied("Employee does not belong to this supermarket.")
    session.closing_cash = Decimal(str(closing_cash))
    if session.closing_cash < 0:
        raise ValidationError("Closing cash cannot be negative.")
    session.closed_by = closed_by
    session.closed_at = timezone.now()
    session.status = RegisterSession.Status.CLOSED
    session.full_clean()
    session.save()
    return session
