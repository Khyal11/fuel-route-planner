import csv
import requests
from math import radians, sin, cos, sqrt, atan2
from django.http import JsonResponse
from django.shortcuts import render
from django.conf import settings
from decouple import config
import logging
import os

# Configure logging
logging.basicConfig(filename='fuel_route.log', level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

# Constants
INPUT_CSV = "fuel_prices/fuel_prices_geocoded.csv"
MAP_API_KEY = config('MAP_API_KEY')
VEHICLE_RANGE_MILES = 500
MPG = 10

def haversine(lat1, lon1, lat2, lon2):
    R = 3958.8
    lat1, lon1, lat2, lon2 = map(radians, [lat1, lon1, lat2, lon2])
    dlat, dlon = lat2 - lat1, lon2 - lon1
    a = sin(dlat/2)**2 + cos(lat1) * cos(lat2) * sin(dlon/2)**2
    return 2 * R * atan2(sqrt(a), sqrt(1 - a))

def geocode_location(location):
    logging.info(f"Geocoding location: {location}")
    url = "https://nominatim.openstreetmap.org/search"
    params = {'q': f"{location}, USA", 'format': 'json', 'limit': 1}
    headers = {'User-Agent': 'FuelRouteApp/1.0'}
    try:
        response = requests.get(url, params=params, headers=headers, timeout=5)
        if response.status_code == 200 and response.json():
            lat = float(response.json()[0]['lat'])
            lon = float(response.json()[0]['lon'])
            logging.info(f"Geocoded {location} to ({lat}, {lon})")
            return lat, lon
        logging.warning(f"Geocoding failed for {location}: Status {response.status_code}, Response: {response.text}")
    except requests.RequestException as e:
        logging.error(f"Geocoding error for {location}: {e}")
    return None, None

def get_route(start_lat, start_lon, end_lat, end_lon):
    logging.info(f"Fetching route from ({start_lat}, {start_lon}) to ({end_lat}, {end_lon})")
    url = f"https://api.openrouteservice.org/v2/directions/driving-car?api_key={MAP_API_KEY}&start={start_lon},{start_lat}&end={end_lon},{end_lat}"
    headers = {'Authorization': MAP_API_KEY}
    try:
        response = requests.get(url, headers=headers, timeout=10)
        if response.status_code == 200 and 'features' in response.json():
            data = response.json()
            route_distance = data['features'][0]['properties']['segments'][0]['distance'] / 1609
            route_map = f"https://www.openstreetmap.org/directions?engine=ors-car&route={start_lat},{start_lon};{end_lat},{end_lon}"
            logging.info(f"Route fetched: {route_distance} miles")
            return route_distance, route_map
        logging.warning(f"Route API failed: Status {response.status_code}, Response: {response.text}")
    except requests.RequestException as e:
        logging.error(f"Route fetch error: {e}")
    return None, None

def find_fuel_stops(route_distance, start_lat, start_lon, end_lat, end_lon):
    try:
        csv_path = settings.BASE_DIR / INPUT_CSV
        if not os.path.exists(csv_path):
            logging.error(f"CSV file not found at {csv_path}")
            return []
        with open(csv_path, newline='', encoding='utf-8') as infile:
            reader = csv.DictReader(infile)
            stations = [s for s in reader if s['Retail Price'] and s['Retail Price'].strip()]
            logging.info(f"Loaded {len(stations)} valid stations from {csv_path}")
    except Exception as e:
        logging.error(f"CSV error: {e}")
        return []

    fuel_stops = []
    current_stop = 0
    total_route_dist = haversine(start_lat, start_lon, end_lat, end_lon)

    while current_stop * VEHICLE_RANGE_MILES < route_distance:
        cheapest_station = None
        cheapest_price = float("inf")
        station_distance_from_start = None

        for station in stations:
            try:
                lat, lon = float(station['Latitude']), float(station['Longitude'])
                price = float(station['Retail Price'])
                dist_from_start = haversine(start_lat, start_lon, lat, lon)
                dist_to_end = haversine(lat, lon, end_lat, end_lon)
                if (current_stop * VEHICLE_RANGE_MILES <= dist_from_start <= (current_stop + 1) * VEHICLE_RANGE_MILES + 50 and
                    dist_from_start + dist_to_end <= total_route_dist * 1.2):  # 20% buffer
                    if price < cheapest_price:
                        cheapest_price = price
                        cheapest_station = station
                        station_distance_from_start = dist_from_start
            except ValueError as e:
                logging.warning(f"ValueError for {station['Truckstop Name']}: {e}")
                continue

        if cheapest_station:
            segment_distance = min(VEHICLE_RANGE_MILES, route_distance - (current_stop * VEHICLE_RANGE_MILES))
            fuel_needed = segment_distance / MPG
            cost = round(fuel_needed * cheapest_price, 2)
            fuel_stops.append({
                "station": cheapest_station["Truckstop Name"],
                "location": f"{cheapest_station['City']}, {cheapest_station['State']}",
                "price_per_gallon": cheapest_price,
                "fuel_needed": round(fuel_needed, 2),
                "cost": cost,
                "distance_from_start": round(station_distance_from_start, 2),
                "lat": float(cheapest_station['Latitude']),
                "lon": float(cheapest_station['Longitude'])
            })
            current_stop += 1
        else:
            break

    remaining_distance = route_distance - (current_stop * VEHICLE_RANGE_MILES)
    if remaining_distance > 0:
        remaining_gallons = remaining_distance / MPG
        cheapest_station = None
        cheapest_price = float("inf")
        station_distance_from_start = None

        for station in stations:
            try:
                lat, lon = float(station['Latitude']), float(station['Longitude'])
                price = float(station['Retail Price'])
                dist_from_start = haversine(start_lat, start_lon, lat, lon)
                dist_to_end = haversine(lat, lon, end_lat, end_lon)
                if dist_from_start <= route_distance + 50 and dist_from_start + dist_to_end <= total_route_dist * 1.2:
                    if price < cheapest_price:
                        cheapest_price = price
                        cheapest_station = station
                        station_distance_from_start = dist_from_start
            except ValueError:
                continue

        if cheapest_station:
            cost = round(remaining_gallons * cheapest_price, 2)
            fuel_stops.append({
                "station": cheapest_station["Truckstop Name"],
                "location": f"{cheapest_station['City']}, {cheapest_station['State']}",
                "price_per_gallon": cheapest_price,
                "fuel_needed": round(remaining_gallons, 2),
                "cost": cost,
                "distance_from_start": round(station_distance_from_start, 2),
                "lat": float(cheapest_station['Latitude']),
                "lon": float(cheapest_station['Longitude'])
            })

    return fuel_stops

def route_view(request):
    if request.method == 'POST':
        logging.info("Processing route_view request...")
        start_location = request.POST.get('start_location')
        end_location = request.POST.get('end_location')
        logging.info(f"POST data: Start: {start_location}, End: {end_location}")

        start_lat, start_lon = geocode_location(start_location)
        end_lat, end_lon = geocode_location(end_location)

        if start_lat is None or end_lat is None:
            logging.error("Geocoding error for locations")
            return render(request, 'routing/error.html', {'error': 'Could not fetch coordinates for given locations.'})

        route_distance, route_map = get_route(start_lat, start_lon, end_lat, end_lon)
        if route_distance is None:
            logging.error("Route fetch error")
            return render(request, 'routing/error.html', {'error': 'Route not found.'})

        fuel_stops = find_fuel_stops(route_distance, start_lat, start_lon, end_lat, end_lon)
        total_cost = sum(stop["cost"] for stop in fuel_stops)

        context = {
            'start_location': start_location,
            'end_location': end_location,
            'start_coords': f"{start_lat}, {start_lon}",
            'end_coords': f"{end_lat}, {end_lon}",
            'route_distance': f"{route_distance:.2f} miles",
            'route_map': route_map,
            'fuel_stops': fuel_stops,
            'total_cost': f"${total_cost:.2f}"
        }
        logging.info(f"Rendering result with context: {context}")
        return render(request, 'routing/result.html', context)

    logging.info("Rendering index.html")
    return render(request, 'routing/index.html')

def error_view(request):
    error = request.GET.get('error', 'An error occurred.')
    logging.error(f"Error view rendered: {error}")
    return render(request, 'routing/error.html', {'error': error})