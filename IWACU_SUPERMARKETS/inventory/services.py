from decimal import Decimal
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from inventory.models import StockBalance, StockMovement, InventoryLocation, StockReservation


@transaction.atomic
def apply_stock_movement(*, listing, location, quantity_delta, movement_type, performed_by=None, unit_cost=None, reference_type="", reference_id="", notes=""):
    delta = Decimal(str(quantity_delta))
    if delta == 0:
        raise ValidationError("Stock movement cannot be zero.")
    if listing.branch_id != location.branch_id:
        raise ValidationError("Inventory location must belong to the listing branch.")
    balance, _ = StockBalance.objects.get_or_create(
        listing=listing, location=location,
        defaults={"quantity_on_hand": Decimal("0"), "reserved_quantity": Decimal("0")},
    )
    balance = StockBalance.objects.select_for_update().get(pk=balance.pk)
    new_quantity = balance.quantity_on_hand + delta
    if new_quantity < balance.reserved_quantity:
        raise ValidationError("Movement would reduce stock below already reserved quantity.")
    if new_quantity < 0:
        raise ValidationError("Insufficient stock.")
    balance.quantity_on_hand = new_quantity
    balance.full_clean()
    balance.save(update_fields=["quantity_on_hand", "updated_at"])
    movement = StockMovement(
        listing=listing, location=location,
        movement_type=movement_type,
        quantity=abs(delta), quantity_delta=delta,
        unit_cost=unit_cost, reference_type=reference_type,
        reference_id=str(reference_id), notes=notes,
        performed_by=performed_by,
    )
    movement.full_clean()
    movement.save()
    return movement


@transaction.atomic
def reserve_stock(*, order_item, location, quantity, expires_at=None):
    quantity = Decimal(str(quantity))
    listing = order_item.listing
    if listing.branch_id != location.branch_id:
        raise ValidationError("Reservation location does not match listing branch.")
    balance, _ = StockBalance.objects.get_or_create(
        listing=listing, location=location,
        defaults={"quantity_on_hand": Decimal("0"), "reserved_quantity": Decimal("0")},
    )
    balance = StockBalance.objects.select_for_update().get(pk=balance.pk)
    if quantity <= 0 or balance.available_quantity < quantity:
        raise ValidationError("Insufficient available stock to reserve this quantity.")
    balance.reserved_quantity += quantity
    balance.full_clean()
    balance.save(update_fields=["reserved_quantity", "updated_at"])
    reservation = StockReservation(
        order_item=order_item, listing=listing, location=location,
        quantity=quantity, expires_at=expires_at,
    )
    reservation.full_clean()
    reservation.save()
    return reservation


@transaction.atomic
def release_reservation(reservation, *, commit=False, performed_by=None):
    reservation = StockReservation.objects.select_for_update().select_related("location", "listing").get(pk=reservation.pk)
    if reservation.status != StockReservation.Status.ACTIVE:
        return reservation
    balance = StockBalance.objects.select_for_update().get(
        listing=reservation.listing, location=reservation.location
    )
    balance.reserved_quantity -= reservation.quantity
    if balance.reserved_quantity < 0:
        raise ValidationError("Reserved stock balance is inconsistent.")
    if commit:
        balance.quantity_on_hand -= reservation.quantity
        if balance.quantity_on_hand < 0:
            raise ValidationError("Insufficient stock to commit reservation.")
        movement = StockMovement(
            listing=reservation.listing,
            location=reservation.location,
            movement_type=StockMovement.MovementType.SALE,
            quantity=reservation.quantity,
            quantity_delta=-reservation.quantity,
            reference_type="order_item",
            reference_id=str(reservation.order_item_id),
            performed_by=performed_by,
            notes="Reserved stock committed to sale.",
        )
        movement.full_clean()
        movement.save()
        reservation.status = StockReservation.Status.COMMITTED
    else:
        reservation.status = StockReservation.Status.RELEASED
    balance.full_clean()
    balance.save(update_fields=["quantity_on_hand", "reserved_quantity", "updated_at"])
    reservation.save(update_fields=["status", "updated_at"])
    return reservation


def find_default_location(branch):
    location = InventoryLocation.objects.filter(branch=branch, is_active=True, is_default=True).first()
    if location:
        return location
    location = InventoryLocation.objects.filter(branch=branch, is_active=True).first()
    if location:
        return location
    raise ValidationError(f"No active inventory location exists for branch {branch.branch_name}.")


@transaction.atomic
def transfer_stock(*, transfer, actor=None):
    from inventory.models import StockTransfer, StockTransferItem
    transfer = StockTransfer.objects.select_for_update().select_related("source_location", "destination_location").get(pk=transfer.pk)
    if transfer.status not in {StockTransfer.Status.APPROVED, StockTransfer.Status.IN_TRANSIT}:
        raise ValidationError("Only approved or in-transit transfers can be received.")
    if not transfer.items.exists():
        raise ValidationError("A stock transfer must contain at least one item.")
    for item in transfer.items.select_related("listing"):
        quantity = item.quantity_sent - item.quantity_received
        if quantity <= 0:
            continue
        apply_stock_movement(
            listing=item.listing, location=transfer.source_location,
            quantity_delta=-quantity,
            movement_type=StockMovement.MovementType.TRANSFER_OUT,
            performed_by=actor, reference_type="stock_transfer",
            reference_id=transfer.pk, notes=transfer.transfer_number,
        )
        apply_stock_movement(
            listing=item.listing, location=transfer.destination_location,
            quantity_delta=quantity,
            movement_type=StockMovement.MovementType.TRANSFER_IN,
            performed_by=actor, reference_type="stock_transfer",
            reference_id=transfer.pk, notes=transfer.transfer_number,
        )
        item.quantity_received += quantity
        item.save(update_fields=["quantity_received", "updated_at"])
    transfer.status = StockTransfer.Status.RECEIVED
    transfer.save(update_fields=["status", "updated_at"])
    return transfer
