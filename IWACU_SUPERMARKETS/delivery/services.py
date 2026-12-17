from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone
from delivery.models import Delivery, DeliveryAssignment, DeliveryEvent


@transaction.atomic
def assign_delivery(*, delivery, assigned_by, partner=None, employee=None):
    delivery = Delivery.objects.select_for_update().select_related("order").get(pk=delivery.pk)
    if delivery.status in {Delivery.Status.DELIVERED, Delivery.Status.CANCELLED, Delivery.Status.FAILED}:
        raise ValidationError("A completed, failed or cancelled delivery cannot be reassigned.")
    if bool(partner) == bool(employee):
        raise ValidationError("Choose exactly one delivery partner or employee.")
    if partner and partner.supermarket_id not in (None, delivery.order.supermarket_id):
        raise PermissionDenied("Delivery partner belongs to another supermarket.")
    if employee and employee.membership.supermarket_id != delivery.order.supermarket_id:
        raise PermissionDenied("Delivery employee belongs to another supermarket.")
    assignment = DeliveryAssignment(delivery=delivery, partner=partner, employee=employee, assigned_by=assigned_by)
    assignment.full_clean()
    assignment.save()
    old = delivery.status
    delivery.status = Delivery.Status.ASSIGNED
    delivery.delivery_partner = partner
    delivery.save(update_fields=["status", "delivery_partner", "updated_at"])
    DeliveryEvent.objects.create(delivery=delivery, status=delivery.status, description="Delivery assigned.", recorded_by=assigned_by)
    return assignment


@transaction.atomic
def update_delivery_status(*, delivery, status, actor=None, description="", latitude=None, longitude=None):
    delivery = Delivery.objects.select_for_update().get(pk=delivery.pk)
    transitions = {
        Delivery.Status.PENDING: {Delivery.Status.ASSIGNED, Delivery.Status.CANCELLED},
        Delivery.Status.ASSIGNED: {Delivery.Status.PICKED_UP, Delivery.Status.CANCELLED},
        Delivery.Status.PICKED_UP: {Delivery.Status.IN_TRANSIT, Delivery.Status.FAILED},
        Delivery.Status.IN_TRANSIT: {Delivery.Status.DELIVERED, Delivery.Status.FAILED},
        Delivery.Status.FAILED: {Delivery.Status.ASSIGNED, Delivery.Status.CANCELLED},
    }
    if status == delivery.status:
        return delivery
    if status not in transitions.get(delivery.status, set()):
        raise ValidationError(f"Invalid delivery transition from {delivery.status} to {status}.")
    delivery.status = status
    if status == Delivery.Status.DELIVERED:
        delivery.delivered_at = timezone.now()
    delivery.save(update_fields=["status", "delivered_at", "updated_at"])
    DeliveryEvent.objects.create(delivery=delivery, status=status, description=description, latitude=latitude, longitude=longitude, recorded_by=actor)
    return delivery
