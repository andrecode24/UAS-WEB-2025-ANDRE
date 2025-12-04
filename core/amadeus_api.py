"""
Amadeus API Helper Module
Handles all communication with Amadeus Test API
"""

import requests
from datetime import datetime, timedelta
from django.conf import settings
from django.core.cache import cache


class AmadeusAPIError(Exception):
    """Custom exception for Amadeus API errors"""
    pass


# Global token storage (simple approach)
_access_token = None
_token_expiry = None


def get_access_token():
    """
    Get Amadeus API access token.
    Uses simple in-memory caching to avoid repeated token requests.
    """
    global _access_token, _token_expiry

    # Check if token is still valid
    if _access_token and _token_expiry and datetime.now() < _token_expiry:
        return _access_token

    # Request new token
    url = f"{settings.AMADEUS_BASE_URL}/v1/security/oauth2/token"
    headers = {
        "Content-Type": "application/x-www-form-urlencoded"
    }
    data = {
        "grant_type": "client_credentials",
        "client_id": settings.AMADEUS_CLIENT_ID,
        "client_secret": settings.AMADEUS_CLIENT_SECRET
    }

    try:
        response = requests.post(url, headers=headers, data=data)
        response.raise_for_status()

        result = response.json()
        _access_token = result['access_token']
        # Set expiry to 5 minutes before actual expiry for safety
        expires_in = result.get('expires_in', 1799)
        _token_expiry = datetime.now() + timedelta(seconds=expires_in - 300)

        return _access_token
    except requests.exceptions.RequestException as e:
        raise AmadeusAPIError(f"Failed to get access token: {str(e)}")


def search_locations(keyword):
    """
    Search for airports and cities using Amadeus Location API.

    Args:
        keyword (str): Search keyword (city name or airport code)

    Returns:
        list: List of location dictionaries with iataCode and name
    """
    token = get_access_token()
    url = f"{settings.AMADEUS_BASE_URL}/v1/reference-data/locations"

    headers = {
        "Authorization": f"Bearer {token}"
    }
    params = {
        "subType": "CITY,AIRPORT",
        "keyword": keyword,
        "view": "LIGHT"
    }

    try:
        response = requests.get(url, headers=headers, params=params)
        response.raise_for_status()

        result = response.json()
        locations = []

        for location in result.get('data', []):
            locations.append({
                'iataCode': location.get('iataCode'),
                'name': location.get('name'),
                'cityName': location.get('address', {}).get('cityName', ''),
                'countryName': location.get('address', {}).get('countryName', '')
            })

        return locations
    except requests.exceptions.RequestException as e:
        raise AmadeusAPIError(f"Failed to search locations: {str(e)}")


def search_flights(origin_code, destination_code, departure_date, return_date=None, adults=1):
    """
    Search for flight offers using Amadeus Flight Offers Search API.

    Args:
        origin_code (str): Origin airport IATA code
        destination_code (str): Destination airport IATA code
        departure_date (str): Departure date in YYYY-MM-DD format
        return_date (str, optional): Return date in YYYY-MM-DD format for round trip
        adults (int): Number of adult passengers

    Returns:
        list: List of flight offers
    """
    token = get_access_token()
    url = f"{settings.AMADEUS_BASE_URL}/v2/shopping/flight-offers"

    headers = {
        "Authorization": f"Bearer {token}"
    }
    params = {
        "originLocationCode": origin_code,
        "destinationLocationCode": destination_code,
        "departureDate": departure_date,
        "adults": adults,
        "max": 10  # Limit results to 10 offers
    }

    if return_date:
        params["returnDate"] = return_date

    try:
        response = requests.get(url, headers=headers, params=params)
        response.raise_for_status()

        result = response.json()
        return result.get('data', [])
    except requests.exceptions.RequestException as e:
        error_msg = f"Failed to search flights: {str(e)}"
        if hasattr(e.response, 'text'):
            error_msg += f" - Response: {e.response.text}"
        raise AmadeusAPIError(error_msg)


def price_flight_offer(flight_offer):
    """
    Confirm pricing for a selected flight offer using Flight Offers Price API.
    This API validates and updates the price before booking.

    Args:
        flight_offer (dict): Flight offer object from search results

    Returns:
        dict: Priced flight offer with confirmed price
    """
    token = get_access_token()
    url = f"{settings.AMADEUS_BASE_URL}/v1/shopping/flight-offers/pricing"

    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
        "X-HTTP-Method-Override": "GET"
    }

    body = {
        "data": {
            "type": "flight-offers-pricing",
            "flightOffers": [flight_offer]
        }
    }

    try:
        response = requests.post(url, headers=headers, json=body)
        response.raise_for_status()

        result = response.json()
        # Return the first priced flight offer
        if result.get('data', {}).get('flightOffers'):
            return result['data']['flightOffers'][0]
        else:
            raise AmadeusAPIError("No priced flight offer returned")
    except requests.exceptions.RequestException as e:
        error_msg = f"Failed to price flight offer: {str(e)}"
        if hasattr(e.response, 'text'):
            error_msg += f" - Response: {e.response.text}"
        raise AmadeusAPIError(error_msg)


def create_flight_order(priced_flight_offer, traveler_data):
    """
    Create a flight booking using Amadeus Flight Create Orders API.

    Args:
        priced_flight_offer (dict): Priced flight offer from price_flight_offer()
        traveler_data (dict): Dictionary containing traveler information:
            - first_name (str)
            - last_name (str)
            - passport_number (str)
            - date_of_birth (str): YYYY-MM-DD format
            - nationality (str): Two-letter country code
            - passport_expiry (str): YYYY-MM-DD format

    Returns:
        dict: Created flight order with booking reference
    """
    token = get_access_token()
    url = f"{settings.AMADEUS_BASE_URL}/v1/booking/flight-orders"

    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json"
    }

    # Build travelers array
    travelers = [{
        "id": "1",
        "dateOfBirth": traveler_data.get('date_of_birth', '1990-01-01'),
        "name": {
            "firstName": traveler_data['first_name'],
            "lastName": traveler_data['last_name']
        },
        "contact": {
            "emailAddress": traveler_data.get('email', 'test@example.com'),
            "phones": [{
                "deviceType": "MOBILE",
                "countryCallingCode": "62",
                "number": traveler_data.get('phone', '123456789')
            }]
        },
        "documents": [{
            "documentType": "PASSPORT",
            "number": traveler_data['passport_number'],
            "expiryDate": traveler_data.get('passport_expiry', '2030-12-31'),
            "issuanceCountry": traveler_data.get('nationality', 'ID'),
            "nationality": traveler_data.get('nationality', 'ID'),
            "holder": True
        }]
    }]

    body = {
        "data": {
            "type": "flight-order",
            "flightOffers": [priced_flight_offer],
            "travelers": travelers
        }
    }

    try:
        response = requests.post(url, headers=headers, json=body)
        response.raise_for_status()

        result = response.json()
        return result.get('data', {})
    except requests.exceptions.RequestException as e:
        error_msg = f"Failed to create flight order: {str(e)}"
        if hasattr(e.response, 'text'):
            error_msg += f" - Response: {e.response.text}"
        raise AmadeusAPIError(error_msg)


def get_airline_name(iata_code):
    """
    Get airline name from IATA code.
    This is a simple helper - could be enhanced with actual API call.

    Args:
        iata_code (str): Airline IATA code

    Returns:
        str: Airline name
    """
    # Common airlines mapping (can be extended)
    airlines = {
        'AA': 'American Airlines',
        'UA': 'United Airlines',
        'BA': 'British Airways',
        'LH': 'Lufthansa',
        'AF': 'Air France',
        'KL': 'KLM',
        'GA': 'Garuda Indonesia',
        'QZ': 'AirAsia',
        'SQ': 'Singapore Airlines',
        'QR': 'Qatar Airways',
        'EK': 'Emirates',
        'TG': 'Thai Airways',
        'MH': 'Malaysia Airlines',
        'PR': 'Philippine Airlines',
        'VN': 'Vietnam Airlines',
        'IB': 'Iberia',
        'DL': 'Delta Air Lines',
    }

    return airlines.get(iata_code, iata_code)
