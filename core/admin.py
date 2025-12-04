from django.contrib import admin
from .models import Booking


@admin.register(Booking)
class BookingAdmin(admin.ModelAdmin):
    """
    Admin interface for Booking model
    """
    list_display = [
        'booking_reference',
        'passenger_name',
        'origin',
        'destination',
        'departure_date',
        'total_price',
        'currency',
        'created_at'
    ]
    list_filter = ['departure_date', 'currency', 'created_at']
    search_fields = ['booking_reference', 'passenger_name', 'passport_number']
    readonly_fields = ['created_at', 'updated_at']
    ordering = ['-created_at']

    fieldsets = (
        ('Booking Information', {
            'fields': ('booking_reference', 'order_id')
        }),
        ('Passenger Information', {
            'fields': ('passenger_name', 'passport_number')
        }),
        ('Flight Information', {
            'fields': (
                'origin',
                'destination',
                'departure_date',
                'return_date',
                'airline_code',
                'flight_number'
            )
        }),
        ('Price Information', {
            'fields': ('total_price', 'currency')
        }),
        ('Metadata', {
            'fields': ('created_at', 'updated_at', 'raw_response')
        }),
    )
