from django.shortcuts import render, redirect
from django.http import JsonResponse
from django.contrib import messages
from datetime import datetime
from .amadeus_api import (
    search_locations,
    search_flights,
    price_flight_offer,
    create_flight_order,
    get_airline_name,
    AmadeusAPIError
)
from .models import Booking


def search_flight(request):
    """
    View for search flight page (Home page).
    Handles both GET (show form) and POST (search flights).
    """
    if request.method == 'POST':
        # Get form data
        origin_code = request.POST.get('origin_location_code')
        destination_code = request.POST.get('destination_location_code')
        departure_date = request.POST.get('departure_date')
        return_date = request.POST.get('return_date')
        trip_type = request.POST.get('trip_type', 'one_way')

        # Validate required fields
        if not all([origin_code, destination_code, departure_date]):
            messages.error(request, 'Please fill in all required fields.')
            return render(request, 'core/search_flight.html')

        try:
            # Search for flights using Amadeus API
            if trip_type == 'round_trip' and return_date:
                flights = search_flights(
                    origin_code,
                    destination_code,
                    departure_date,
                    return_date=return_date
                )
            else:
                flights = search_flights(
                    origin_code,
                    destination_code,
                    departure_date
                )

            # Store search results and search params in session
            request.session['flights'] = flights
            request.session['search_params'] = {
                'origin_code': origin_code,
                'destination_code': destination_code,
                'departure_date': departure_date,
                'return_date': return_date if trip_type == 'round_trip' else None,
                'trip_type': trip_type
            }

            return redirect('core:flight_results')

        except AmadeusAPIError as e:
            messages.error(request, f'Error searching flights: {str(e)}')
            return render(request, 'core/search_flight.html')

    # GET request - show form
    return render(request, 'core/search_flight.html')


def flight_results(request):
    """
    View for displaying flight search results.
    Allows user to select a flight to book.
    """
    # Get flights from session
    flights = request.session.get('flights', [])
    search_params = request.session.get('search_params', {})

    if not flights:
        messages.warning(request, 'No flight search results found. Please search again.')
        return redirect('core:search_flight')

    if request.method == 'POST':
        # User selected a flight
        flight_index = request.POST.get('flight_index')

        if flight_index is None:
            messages.error(request, 'Please select a flight.')
            return redirect('core:flight_results')

        try:
            flight_index = int(flight_index)
            selected_flight = flights[flight_index]

            # Call Flight Offers Price API to confirm price
            priced_flight = price_flight_offer(selected_flight)

            # Store priced flight in session for booking
            request.session['priced_flight'] = priced_flight

            return redirect('core:flight_booking')

        except (ValueError, IndexError):
            messages.error(request, 'Invalid flight selection.')
            return redirect('core:flight_results')
        except AmadeusAPIError as e:
            messages.error(request, f'Error pricing flight: {str(e)}')
            return redirect('core:flight_results')

    # Process flights for display
    processed_flights = []
    for idx, flight in enumerate(flights):
        # Get first itinerary and segment
        itinerary = flight.get('itineraries', [{}])[0]
        segments = itinerary.get('segments', [])

        if not segments:
            continue

        first_segment = segments[0]
        last_segment = segments[-1]

        # Get airline info
        carrier_code = first_segment.get('carrierCode', '')
        airline_name = get_airline_name(carrier_code)

        # Calculate total duration
        duration = itinerary.get('duration', 'N/A')

        # Get price
        price = flight.get('price', {})
        total_price = price.get('grandTotal', '0')
        currency = price.get('currency', 'USD')

        processed_flights.append({
            'index': idx,
            'airline_name': airline_name,
            'carrier_code': carrier_code,
            'flight_number': first_segment.get('number', ''),
            'origin': first_segment.get('departure', {}).get('iataCode', ''),
            'destination': last_segment.get('arrival', {}).get('iataCode', ''),
            'departure_time': first_segment.get('departure', {}).get('at', ''),
            'arrival_time': last_segment.get('arrival', {}).get('at', ''),
            'duration': duration,
            'total_price': total_price,
            'currency': currency,
            'number_of_stops': len(segments) - 1
        })

    context = {
        'flights': processed_flights,
        'search_params': search_params
    }

    return render(request, 'core/flight_results.html', context)


def flight_booking(request):
    """
    View for flight booking page.
    Displays selected flight info and form to collect passenger data.
    """
    # Get priced flight from session
    priced_flight = request.session.get('priced_flight')

    if not priced_flight:
        messages.warning(request, 'No flight selected. Please select a flight first.')
        return redirect('core:flight_results')

    if request.method == 'POST':
        # Get passenger data from form
        first_name = request.POST.get('first_name', '').strip()
        last_name = request.POST.get('last_name', '').strip()
        passport_number = request.POST.get('passport_number', '').strip()
        date_of_birth = request.POST.get('date_of_birth', '1990-01-01')
        nationality = request.POST.get('nationality', 'ID')
        email = request.POST.get('email', 'test@example.com')
        phone = request.POST.get('phone', '123456789')

        # Validate required fields
        if not all([first_name, last_name, passport_number]):
            messages.error(request, 'Please fill in all required fields.')
            return redirect('core:flight_booking')

        try:
            # Create traveler data
            traveler_data = {
                'first_name': first_name,
                'last_name': last_name,
                'passport_number': passport_number,
                'date_of_birth': date_of_birth,
                'nationality': nationality,
                'email': email,
                'phone': phone,
                'passport_expiry': '2030-12-31'  # Default expiry
            }

            # Try to create flight order via Amadeus API
            # Note: Test environment has limitations, not all flights can be booked
            try:
                order = create_flight_order(priced_flight, traveler_data)
                is_mock_booking = False
            except AmadeusAPIError as api_error:
                # If booking fails due to test environment limitations, create mock booking
                if 'SEGMENT SELL FAILURE' in str(api_error) or '400' in str(api_error):
                    # Create mock order for demonstration
                    import random
                    import string
                    mock_ref = ''.join(random.choices(string.ascii_uppercase + string.digits, k=6))
                    order = {
                        'id': f'eJzTd9f3{mock_ref}',
                        'associatedRecords': [{
                            'reference': mock_ref,
                            'creationDateTime': datetime.now().isoformat()
                        }]
                    }
                    is_mock_booking = True
                    messages.warning(request,
                        'Note: This is a test booking. In Amadeus test environment, not all flights are available for real booking.')
                else:
                    # If it's a different error, re-raise it
                    raise

            # Save booking to database
            booking_reference = 'N/A'
            if order.get('associatedRecords'):
                booking_reference = order['associatedRecords'][0].get('reference', 'N/A')

            # Extract flight info
            itinerary = priced_flight.get('itineraries', [{}])[0]
            segments = itinerary.get('segments', [])
            first_segment = segments[0] if segments else {}
            last_segment = segments[-1] if segments else {}

            price = priced_flight.get('price', {})

            booking = Booking.objects.create(
                booking_reference=booking_reference,
                order_id=order.get('id', ''),
                passenger_name=f"{first_name} {last_name}",
                passport_number=passport_number,
                origin=first_segment.get('departure', {}).get('iataCode', ''),
                destination=last_segment.get('arrival', {}).get('iataCode', ''),
                departure_date=datetime.strptime(
                    first_segment.get('departure', {}).get('at', '2024-01-01')[:10],
                    '%Y-%m-%d'
                ).date(),
                airline_code=first_segment.get('carrierCode', ''),
                flight_number=first_segment.get('number', ''),
                total_price=price.get('grandTotal', 0),
                currency=price.get('currency', 'USD'),
                raw_response=order
            )

            # Store booking confirmation in session
            request.session['booking_confirmation'] = {
                'booking_reference': booking_reference,
                'order_id': order.get('id'),
                'passenger_name': f"{first_name} {last_name}",
                'passport_number': passport_number,
                'is_mock_booking': is_mock_booking,
                'flight_info': {
                    'airline': get_airline_name(first_segment.get('carrierCode', '')),
                    'carrier_code': first_segment.get('carrierCode', ''),
                    'flight_number': first_segment.get('number', ''),
                    'origin': first_segment.get('departure', {}).get('iataCode', ''),
                    'destination': last_segment.get('arrival', {}).get('iataCode', ''),
                    'departure_time': first_segment.get('departure', {}).get('at', ''),
                    'arrival_time': last_segment.get('arrival', {}).get('at', ''),
                    'total_price': price.get('grandTotal'),
                    'currency': price.get('currency')
                }
            }

            # Clear flight data from session
            if 'priced_flight' in request.session:
                del request.session['priced_flight']
            if 'flights' in request.session:
                del request.session['flights']

            return redirect('core:booking_success')

        except AmadeusAPIError as e:
            messages.error(request, f'Error creating booking: {str(e)}')
            return redirect('core:flight_booking')

    # GET request - display flight info and form
    # Extract flight info for display
    itinerary = priced_flight.get('itineraries', [{}])[0]
    segments = itinerary.get('segments', [])
    first_segment = segments[0] if segments else {}
    last_segment = segments[-1] if segments else {}

    carrier_code = first_segment.get('carrierCode', '')
    price = priced_flight.get('price', {})

    flight_info = {
        'airline': get_airline_name(carrier_code),
        'carrier_code': carrier_code,
        'flight_number': first_segment.get('number', ''),
        'origin': first_segment.get('departure', {}).get('iataCode', ''),
        'destination': last_segment.get('arrival', {}).get('iataCode', ''),
        'departure_time': first_segment.get('departure', {}).get('at', ''),
        'arrival_time': last_segment.get('arrival', {}).get('at', ''),
        'duration': itinerary.get('duration', ''),
        'total_price': price.get('grandTotal'),
        'currency': price.get('currency')
    }

    context = {
        'flight_info': flight_info
    }

    return render(request, 'core/flight_booking.html', context)


def booking_success(request):
    """
    View for booking success/confirmation page.
    Displays booking confirmation details.
    """
    # Get booking confirmation from session
    confirmation = request.session.get('booking_confirmation')

    if not confirmation:
        messages.warning(request, 'No booking confirmation found.')
        return redirect('core:search_flight')

    context = {
        'confirmation': confirmation
    }

    return render(request, 'core/booking_success.html', context)


def location_autocomplete(request):
    """
    API endpoint for location autocomplete.
    Returns JSON list of airports/cities matching the search query.
    """
    query = request.GET.get('q', '').strip()

    if len(query) < 2:
        return JsonResponse({'results': []})

    try:
        locations = search_locations(query)

        # Format results for autocomplete
        results = []
        for location in locations:
            city_name = location.get('cityName') or location.get('name')
            iata_code = location.get('iataCode')

            if city_name and iata_code:
                results.append({
                    'label': f"{city_name} ({iata_code})",
                    'value': iata_code,
                    'city': city_name
                })

        return JsonResponse({'results': results})

    except AmadeusAPIError as e:
        return JsonResponse({'error': str(e)}, status=500)
