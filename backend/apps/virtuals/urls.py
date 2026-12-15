from django.urls import path

from .views import (
    AdminLeaguesView, AdminMatchesView, AdminSettingsView, AdminStatsView, AdminTeamsView,
    BoardView, MyTicketsView, OverviewView, TicketView,
)

urlpatterns = [
    path('virtual/', OverviewView.as_view(), name='virtual-overview'),
    path('virtual/leagues/<slug:code>/', BoardView.as_view(), name='virtual-board'),
    path('virtual/tickets/', TicketView.as_view(), name='virtual-tickets'),
    path('virtual/my-tickets/', MyTicketsView.as_view(), name='virtual-my-tickets'),
    path('admin/virtual/settings/', AdminSettingsView.as_view(), name='admin-virtual-settings'),
    path('admin/virtual/leagues/', AdminLeaguesView.as_view(), name='admin-virtual-leagues'),
    path('admin/virtual/leagues/<slug:code>/pause/', AdminLeaguesView.as_view(action='pause'), name='admin-virtual-pause'),
    path('admin/virtual/leagues/<slug:code>/resume/', AdminLeaguesView.as_view(action='resume'), name='admin-virtual-resume'),
    path('admin/virtual/teams/', AdminTeamsView.as_view(), name='admin-virtual-teams'),
    path('admin/virtual/teams/<int:pk>/', AdminTeamsView.as_view(), name='admin-virtual-team'),
    path('admin/virtual/matches/', AdminMatchesView.as_view(), name='admin-virtual-matches'),
    path('admin/virtual/matches/<int:pk>/void/', AdminMatchesView.as_view(), name='admin-virtual-void'),
    path('admin/virtual/stats/', AdminStatsView.as_view(), name='admin-virtual-stats'),
]
