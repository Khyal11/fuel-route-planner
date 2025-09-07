# routing/utils.py
import csv
import os
import requests
import time
import pandas as pd
import numpy as np
from geopy.distance import geodesic
from scipy.spatial import cKDTree
from django.conf import settings
from django.core.cache import cache

# --- Load Fuel Station Data from CSV ---
def load_fuel_stations():
    """
    Loads fuel.csv station data from CSV with cached results.
    Uses pre-geocoded lat/lon to avoid redundant geocoding.
    Returns a pandas DataFrame.
    """
    csv_path = os.path.join(settings.BASE_DIR, 'fuel_prices', 'fuel_prices_geocoded.csv')

    # Check cache first
    fuel_prices = cache.get("fuel_prices")
    if fuel_prices is None:
        fuel_prices = pd.read_csv(csv_path)  # Fast loading
        cache.set("fuel_prices", fuel_prices, timeout=3600)  # Cache for 1 hour

    return fuel_prices

FUEL_STATIONS = load_fuel_stations()

# --- Get Route using OpenRouteService ---
def get_route(start_coords, end_coords):
    """
    Calls the OpenRouteService API to get a driving route.
    Uses caching to avoid redundant API calls.
    """
    cache_key = f"route_{start_coords}_{end_coords}"
    cached_route = cache.get(cache_key)

    if cached_route:
        return cached_route  # Return cached result

    url = "https://api.openrouteservice.org/v2/directions/driving-car"
    headers = {'Authorization': settings.ORS_API_KEY, 'Content-Type': 'application/json'}
    body = {"coordinates": [[start_coords[1], start_coords[0]], [end_coords[1], end_coords[0]]]}

    response = requests.post(url, json=body, headers=headers)
    if response.status_code == 200:
        data = response.json()
        route_data = {
            'geometry': data['features'][0]['geometry']['coordinates'],
            'distance': data['features'][0]['properties']['summary']['distance'] / 1609.34
        }
        cache.set(cache_key, route_data, timeout=3600)  # Cache for 1 hour
        return route_data

    raise Exception("Error retrieving route from OpenRouteService")

# --- Compute Fuel Stops Along the Route ---
def compute_fuel_stops(route_geometry, total_distance, max_range=500):
    """
    Finds fuel.csv stops along a given route using fast nearest station lookup (KDTree).
    """
    fuel_prices = load_fuel_stations()

    # Convert fuel.csv stations to NumPy array (lat, lon)
    station_coords = fuel_prices[['Latitude', 'Longitude']].values
    fuel_tree = cKDTree(station_coords)  # KDTree for fast search

    fuel_stops = []

    # Find stops every `max_range` miles
    for i in range(0, int(total_distance), max_range):
        waypoint = route_geometry[i]  # Get route point
        _, nearest_idx = fuel_tree.query(waypoint)  # Fast lookup
        nearest_station = fuel_prices.iloc[nearest_idx].to_dict()
        fuel_stops.append(nearest_station)

    return fuel_stops

# --- Compute Total Fuel Cost ---
def compute_total_fuel_cost(total_distance, stops, mpg=10):
    """
    Computes total fuel.csv cost for a trip, assuming stops at lowest-priced stations.
    """
    avg_price = sum(FUEL_STATIONS['Retail Price']) / len(FUEL_STATIONS)

    max_range = 500
    legs = []
    if total_distance <= max_range:
        legs.append({'distance': total_distance, 'price': avg_price})
    else:
        legs.append({'distance': max_range, 'price': stops[0]['Retail Price'] if stops else avg_price})
        remaining_distance = total_distance - max_range
        num_full_segments = int(remaining_distance // max_range)
        for i in range(num_full_segments):
            station = stops[i] if i < len(stops) else None
            legs.append({'distance': max_range, 'price': station['Retail Price'] if station else avg_price})
        last_leg_distance = remaining_distance % max_range
        if last_leg_distance > 0:
            station = stops[-1] if stops else None
            legs.append({'distance': last_leg_distance, 'price': station['Retail Price'] if station else avg_price})

    total_cost = sum((leg['distance'] / mpg) * leg['price'] for leg in legs)
    return total_cost
