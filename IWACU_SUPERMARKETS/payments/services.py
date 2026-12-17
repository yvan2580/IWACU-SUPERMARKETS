from decimal import Decimal
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from payments.models import Payment, PaymentAllocation, Refund, RefundTransaction
from marketplace.models import Order, MarketplaceCheckout


@transaction.atomic
def mark_payment_succeeded(payment, *, provider_reference=""):
    payment = Payment.objects.select_for_update().select_related("checkout", "order").get(pk=payment.pk)
    if payment.status == Payment.Status.SUCCEEDED:
        return payment
    if payment.status not in {Payment.Status.INITIATED, Payment.Status.PENDING}:
        raise ValidationError("Only initiated or pending payments can succeed.")
    payment.status = Payment.Status.SUCCEEDED
    payment.provider_reference = provider_reference or payment.provider_reference
    payment.paid_at = timezone.now()
    payment.save(update_fields=["status", "provider_reference", "paid_at", "updated_at"])
    if payment.order_id:
        PaymentAllocation.objects.get_or_create(payment=payment, order=payment.order, defaults={"allocated_amount": payment.amount})
    else:
        checkout = MarketplaceCheckout.objects.select_for_update().get(pk=payment.checkout_id)
        orders = list(checkout.orders.order_by("created_at"))
        remaining = payment.amount
        for order in orders:
            allocated = sum((a.allocated_amount for a in order.payment_allocations.filter(payment__status=Payment.Status.SUCCEEDED)), Decimal("0"))
            due = max(Decimal("0"), order.total_amount - allocated)
            amount = min(remaining, due)
            if amount > 0:
                PaymentAllocation.objects.get_or_create(payment=payment, order=order, defaults={"allocated_amount": amount})
                remaining -= amount
            if remaining <= 0:
                break
        paid_total = sum((p.amount for p in checkout.payments.filter(status=Payment.Status.SUCCEEDED)), Decimal("0"))
        checkout.status = MarketplaceCheckout.Status.PAID if paid_total >= checkout.total_amount else MarketplaceCheckout.Status.PENDING_PAYMENT
        checkout.save(update_fields=["status", "updated_at"])
    return payment


@transaction.atomic
def request_refund(*, order, amount, reason, requested_by=None):
    amount = Decimal(str(amount))
    if amount <= 0 or amount > order.total_amount:
        raise ValidationError("Refund amount must be positive and cannot exceed the order total.")
    already_refunded = sum((r.amount for r in order.refunds.exclude(status=Refund.Status.REJECTED)), Decimal("0"))
    if already_refunded + amount > order.total_amount:
        raise ValidationError("Requested refunds exceed the order total.")
    return Refund.objects.create(order=order, amount=amount, reason=reason, requested_by=requested_by)


@transaction.atomic
def complete_refund(refund, *, payment, provider_reference="", processed_by=None):
    refund = Refund.objects.select_for_update().get(pk=refund.pk)
    if refund.status not in {Refund.Status.APPROVED, Refund.Status.PROCESSING}:
        raise ValidationError("Refund must be approved before completion.")
    if payment.order_id != refund.order_id and not (payment.checkout_id and refund.order.checkout_id == payment.checkout_id):
        raise ValidationError("Refund payment does not relate to this order.")
    transaction_record = RefundTransaction.objects.create(
        refund=refund, payment=payment, amount=refund.amount,
        provider_reference=provider_reference, status="completed",
    )
    refund.status = Refund.Status.COMPLETED
    refund.processed_by = processed_by
    refund.processed_at = timezone.now()
    refund.save(update_fields=["status", "processed_by", "processed_at", "updated_at"])
    return transaction_record
