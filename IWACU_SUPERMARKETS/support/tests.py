from django.test import TestCase
from django.core.exceptions import PermissionDenied
from accounts.models import User
from support.models import SupportTicket
from support.services import add_ticket_message


class SupportTests(TestCase):
    def test_ticket_message_creates_reply(self):
        user = User.objects.create_user(email="support-user@example.com", password="TestPassword123!")
        ticket = SupportTicket.objects.create(ticket_number="SUP-001", user=user, subject="Test", description="Need help")
        message = add_ticket_message(ticket=ticket, sender=user, message="Additional details")
        self.assertEqual(ticket.messages.count(), 1)
        self.assertEqual(message.message, "Additional details")

    def test_non_staff_cannot_add_internal_note(self):
        user = User.objects.create_user(email="support-user2@example.com", password="TestPassword123!")
        ticket = SupportTicket.objects.create(ticket_number="SUP-002", user=user, subject="Test", description="Need help")
        with self.assertRaises(PermissionDenied):
            add_ticket_message(ticket=ticket, sender=user, message="Internal", internal_note=True)
