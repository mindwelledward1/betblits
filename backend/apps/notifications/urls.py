from django.urls import path

from .views import (
    AdminPushView, NotificationListView, NotificationReadAllView, NotificationReadView, PushKeyView, PushSubscribeView,
)

urlpatterns = [
    path('notifications/', NotificationListView.as_view(), name='notification-list'),
    path('notifications/<int:pk>/read/', NotificationReadView.as_view(), name='notification-read'),
    path('notifications/read-all/', NotificationReadAllView.as_view(), name='notification-read-all'),
    path('notifications/push/key/', PushKeyView.as_view(), name='push-key'),
    path('notifications/push/subscribe/', PushSubscribeView.as_view(), name='push-subscribe'),
    path('admin/notifications/push/', AdminPushView.as_view(), name='admin-push'),
]
