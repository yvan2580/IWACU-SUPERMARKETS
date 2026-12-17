from django.test import TestCase
from accounts.models import User
from communications.services import create_in_app_notification
from communications.models import Notification


class NotificationTests(TestCase):
    def test_create_in_app_notification(self):
        user = User.objects.create_user(email="notify@example.com", password="TestPassword123!")
        notification = create_in_app_notification(user=user, title="Order update", message="Your order was accepted.")
        self.assertEqual(notification.user, user)
        self.assertEqual(notification.channel, Notification.Channel.IN_APP)
