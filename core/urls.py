"""
URL configuration for core app
"""

from django.urls import path
from . import views

app_name = 'core'

urlpatterns = [
    # Main pages
    path('', views.search_flight, name='search_flight'),
    path('results/', views.flight_results, name='flight_results'),
    path('booking/', views.flight_booking, name='flight_booking'),
    path('booking/success/', views.booking_success, name='booking_success'),

    # API endpoints
    path('api/locations/', views.location_autocomplete, name='location_autocomplete'),
]
