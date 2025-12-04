from django.db import models


class Booking(models.Model):
    """
    Model to store flight booking information
    """
    # Booking reference
    booking_reference = models.CharField(max_length=50, unique=True)
    order_id = models.CharField(max_length=100, blank=True, null=True)

    # Traveler information
    passenger_name = models.CharField(max_length=200)
    passport_number = models.CharField(max_length=50)

    # Flight information
    origin = models.CharField(max_length=3)  # IATA code
    destination = models.CharField(max_length=3)  # IATA code
    departure_date = models.DateField()
    return_date = models.DateField(blank=True, null=True)

    # Airline and flight details
    airline_code = models.CharField(max_length=3, blank=True, null=True)
    flight_number = models.CharField(max_length=10, blank=True, null=True)

    # Price
    total_price = models.DecimalField(max_digits=10, decimal_places=2)
    currency = models.CharField(max_length=3, default='USD')

    # Metadata
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    # Store raw API response (optional)
    raw_response = models.JSONField(blank=True, null=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.booking_reference} - {self.passenger_name}"
