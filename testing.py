import csv
import requests
from math import radians, sin, cos, sqrt, atan2
from decouple import config
from routing.views import MAP_API_KEY

# Constants
INPUT_CSV = "fuel_prices/fuel_prices_geocoded.csv"  # Fuel prices data
MAP_API_KEY = config('MAP_API_KEY')  # Replace with a valid API key
VEHICLE_RANGE_MILES = 500  # Max range per tank
MPG = 10  # Fuel efficiency (miles per gallon)

# Haversine formula to calculate the distance between two coordinates
def haversine(lat1, lon1, lat2, lon2):
    R = 3958.8  # Earth radius in miles
    lat1, lon1, lat2, lon2 = map(radians, [lat1, lon1, lat2, lon2])
    dlat, dlon = lat2 - lat1, lon2 - lon1
    a = sin(dlat/2)**2 + cos(lat1) * cos(lat2) * sin(dlon/2)**2
    return 2 * R * atan2(sqrt(a), sqrt(1 - a))

# Get latitude & longitude for any location using OpenStreetMap
def geocode_location(location):
    url = "https://nominatim.openstreetmap.org/search"
    params = {'q': location, 'format': 'json', 'limit': 1}
    headers = {'User-Agent': 'FuelRouteApp/1.0'}

    try:
        response = requests.get(url, params=params, headers=headers, timeout=5)
        if response.status_code == 200:
            data = response.json()
            if data:
                return float(data[0]['lat']), float(data[0]['lon'])
    except requests.RequestException:
        pass

    return None, None  # If geocoding fails

# Fetch route between two locations using OpenRouteService
def get_route(start_lat, start_lon, end_lat, end_lon):
    url = f"https://api.openrouteservice.org/v2/directions/driving-car?api_key={MAP_API_KEY}&start={start_lon},{start_lat}&end={end_lon},{end_lat}"
    headers = {'Authorization': MAP_API_KEY}
    params = {"start": f"{start_lon},{start_lat}", "end": f"{end_lon},{end_lat}"}

    response = requests.get(url, headers=headers, params=params)

    # print("API Response:", response.status_code, response.text)  # Debugging line

    if response.status_code == 200:
        data = response.json()
        if 'features' in data and data['features']:
            route_distance = data['features'][0]['properties']['segments'][0][
                                 'distance'] / 1609  # Convert meters to miles
            route_map = f"https://www.openstreetmap.org/directions?engine=ors-car&route={start_lat},{start_lon};{end_lat},{end_lon}"
            return route_distance, route_map
        else:
            print("🚨 Error: No route found in API response")
    else:
        print("🚨 API Error:", response.status_code, response.text)

    return None, None


# Find cheapest fuel stops along the route
def find_fuel_stops(route_distance, start_lat, start_lon):
    with open(INPUT_CSV, newline='', encoding='utf-8') as infile:
        reader = csv.DictReader(infile)
        stations = list(reader)

    fuel_stops = []
    remaining_range = VEHICLE_RANGE_MILES

    while remaining_range < route_distance:
        cheapest_station = None
        cheapest_price = float("inf")

        for station in stations:
            try:
                lat, lon = float(station['Latitude']), float(station['Longitude'])
                dist_from_start = haversine(start_lat, start_lon, lat, lon)

                if remaining_range - 50 <= dist_from_start <= remaining_range + 50:  # 50-mile buffer
                    price = float(station['Retail Price'])
                    if price < cheapest_price:
                        cheapest_price = price
                        cheapest_station = station

            except ValueError:
                continue

        if cheapest_station:
            fuel_needed = VEHICLE_RANGE_MILES / MPG
            cost = fuel_needed * cheapest_price
            fuel_stops.append({
                "station": cheapest_station["Truckstop Name"],
                "location": f"{cheapest_station['City']}, {cheapest_station['State']}",
                "price_per_gallon": cheapest_price,
                "fuel_needed": fuel_needed,
                "cost": cost
            })

        remaining_range += VEHICLE_RANGE_MILES  # Move to the next refueling point

    return fuel_stops

# Example usage
if __name__ == "__main__":
    start_location = input("Enter start location: ")
    end_location = input("Enter end location: ")

    start_lat, start_lon = geocode_location(start_location)
    end_lat, end_lon = geocode_location(end_location)

    if start_lat is None or end_lat is None:
        print("🚨 Error: Could not fetch coordinates for given locations.")
        exit()

    print(f"📍 Start: {start_location} -> {start_lat}, {start_lon}")
    print(f"📍 End: {end_location} -> {end_lat}, {end_lon}")

    route_distance, route_map = get_route(start_lat, start_lon, end_lat, end_lon)

    if route_distance is None:
        print("🚨 Error: Could not fetch route.")
        exit()

    print(f"🛣 Total Route Distance: {route_distance:.2f} miles")
    print(f"🗺 Route Map: {route_map}")

    fuel_stops = find_fuel_stops(route_distance, start_lat, start_lon)

    total_cost = sum(stop["cost"] for stop in fuel_stops)

    print("\n🚗 Optimal Fuel Stops:")
    for stop in fuel_stops:
        print(f"⛽ {stop['station']} ({stop['location']}) - ${stop['cost']:.2f}")

    print(f"\n💰 Total Fuel Cost: ${total_cost:.2f}")
