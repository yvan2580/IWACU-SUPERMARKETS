from decimal import Decimal
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from procurement.models import GoodsReceipt, PurchaseOrder, PurchaseOrderItem
from inventory.models import StockBalance, StockMovement


@transaction.atomic
def post_goods_receipt(receipt, *, actor=None):
    receipt = GoodsReceipt.objects.select_for_update().select_related(
        "purchase_order", "destination_location"
    ).get(pk=receipt.pk)
    if receipt.status != GoodsReceipt.Status.DRAFT:
        raise ValidationError("Only draft goods receipts can be posted.")
    if not receipt.items.exists():
        raise ValidationError("A goods receipt must contain at least one item.")
    purchase_order = PurchaseOrder.objects.select_for_update().get(pk=receipt.purchase_order_id)
    for receipt_item in receipt.items.select_related("purchase_order_item__variant"):
        po_item = PurchaseOrderItem.objects.select_for_update().get(pk=receipt_item.purchase_order_item_id)
        accepted_quantity = receipt_item.quantity_received - receipt_item.quantity_rejected
        if accepted_quantity < 0:
            raise ValidationError("Rejected quantity cannot exceed received quantity.")
        if po_item.quantity_received + receipt_item.quantity_received > po_item.quantity_ordered:
            raise ValidationError("Receipt exceeds remaining purchase-order quantity.")
        po_item.quantity_received += accepted_quantity
        po_item.save(update_fields=["quantity_received", "updated_at"])
        if accepted_quantity:
            from catalog.models import BranchListing
            listing = BranchListing.objects.filter(
                branch=purchase_order.branch,
                tenant_product__supermarket=purchase_order.supermarket,
                tenant_product__variant=po_item.variant,
            ).first()
            if not listing:
                raise ValidationError(f"No branch listing exists for variant {po_item.variant_id} at the receiving branch.")
            balance, _ = StockBalance.objects.get_or_create(
                listing=listing, location=receipt.destination_location,
                defaults={"quantity_on_hand": Decimal("0"), "reserved_quantity": Decimal("0")},
            )
            balance = StockBalance.objects.select_for_update().get(pk=balance.pk)
            balance.quantity_on_hand += accepted_quantity
            balance.full_clean()
            balance.save(update_fields=["quantity_on_hand", "updated_at"])
            movement = StockMovement(
                listing=listing, location=receipt.destination_location,
                movement_type=StockMovement.MovementType.RECEIPT,
                quantity=accepted_quantity, quantity_delta=accepted_quantity,
                unit_cost=po_item.unit_cost, reference_type="goods_receipt",
                reference_id=str(receipt.pk), performed_by=actor,
                notes=f"Goods receipt {receipt.receipt_number}",
            )
            movement.full_clean()
            movement.save()
    received_items = purchase_order.items.all()
    if received_items and all(item.quantity_received >= item.quantity_ordered for item in received_items):
        purchase_order.status = PurchaseOrder.Status.RECEIVED
    elif received_items.filter(quantity_received__gt=0).exists():
        purchase_order.status = PurchaseOrder.Status.PARTIAL
    purchase_order.save(update_fields=["status", "updated_at"])
    receipt.status = GoodsReceipt.Status.POSTED
    receipt.save(update_fields=["status", "updated_at"])
    return receipt
