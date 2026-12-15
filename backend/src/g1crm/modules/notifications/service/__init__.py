"""Public package of the notifications module (LLD 1.2)."""

from g1crm.modules.notifications.domain.records import NotificationType
from g1crm.modules.notifications.service.dtos import NotificationTarget, NotificationView
from g1crm.modules.notifications.service.interface import NotificationService

__all__ = ["NotificationService", "NotificationTarget", "NotificationType", "NotificationView"]
