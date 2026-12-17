from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from support.models import SupportTicket, SupportMessage
from communications.services import create_in_app_notification


@transaction.atomic
def add_ticket_message(*, ticket, sender, message, internal_note=False):
    ticket = SupportTicket.objects.select_for_update().get(pk=ticket.pk)
    if internal_note and not sender.is_staff:
        raise PermissionDenied("Only authorized support staff may add internal notes.")
    if ticket.status == SupportTicket.Status.CLOSED:
        raise ValidationError("Closed support tickets cannot receive new messages.")
    entry = SupportMessage.objects.create(ticket=ticket, sender=sender, message=message, is_internal_note=internal_note)
    if not internal_note:
        recipient = ticket.user if sender.pk != ticket.user_id else ticket.assigned_to
        if recipient:
            create_in_app_notification(user=recipient, title=f"Support ticket {ticket.ticket_number}", message="A new support message was added.", notification_type="support.message", payload={"ticket_id": str(ticket.pk)})
    return entry
