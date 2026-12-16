from django.db import transaction
from django.db.models.signals import post_save
from django.dispatch import receiver

from .models import Notification


@receiver(post_save, sender=Notification, dispatch_uid='notifications.push_on_create')
def push_on_create(sender, instance: Notification, created: bool, **kwargs) -> None:
    """Send new notifications to the player's phone, once the transaction commits."""
    if not created:
        return
    from . import push
    if instance.kind not in push.PUSHED_KINDS:
        return

    def _send():
        try:
            from .tasks import push_notification
            push_notification.delay(instance.id)
        except Exception:  # noqa: BLE001 — no queue: skip the push, the inbox still has it
            pass
    transaction.on_commit(_send)
