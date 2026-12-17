from django.core.mail import send_mail
from django.utils import timezone
from communications.models import Notification, NotificationPreference, NotificationTemplate


def create_in_app_notification(*, user, title, message, supermarket=None, notification_type="", payload=None):
    return Notification.objects.create(
        user=user, title=title, message=message,
        supermarket=supermarket, notification_type=notification_type,
        payload=payload or {}, channel=Notification.Channel.IN_APP,
    )


def send_templated_email(*, user, template_code, context=None):
    preferences = getattr(user, "notification_preferences", None)
    if preferences and not preferences.email_enabled:
        return False
    template = NotificationTemplate.objects.get(code=template_code, channel=Notification.Channel.EMAIL, is_active=True)
    context = context or {}
    subject = template.subject_template.format(**context)
    body = template.body_template.format(**context)
    sent = send_mail(subject, body, None, [user.email], fail_silently=False)
    if sent:
        Notification.objects.create(user=user, title=subject, message=body, channel=Notification.Channel.EMAIL, notification_type=template_code, sent_at=timezone.now())
    return bool(sent)
