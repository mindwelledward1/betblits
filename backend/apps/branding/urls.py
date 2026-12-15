from django.urls import path

from .views import AdminMaintenanceView, MaintenanceStatusView, SiteIdentityView, SiteThemeView

urlpatterns = [
    path('branding/theme/', SiteThemeView.as_view(), name='site-theme'),
    path('branding/identity/', SiteIdentityView.as_view(), name='site-identity'),
    path('maintenance/', MaintenanceStatusView.as_view(), name='maintenance-status'),
    path('admin/maintenance/', AdminMaintenanceView.as_view(), name='admin-maintenance'),
]
