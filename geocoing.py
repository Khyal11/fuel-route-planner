import csv
import requests
import concurrent.futures
import time
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type
import logging
from pathlib import Path

# Configure logging
logging.basicConfig(filename='geocoding.log', level=logging.INFO,
                    format='%(asctime)s - %(levelname)s - %(message)s')

# State Abbreviation to Full Name Mapping
STATE_ABBREVIATIONS = {
    "AL": "Alabama", "AK": "Alaska", "AZ": "Arizona", "AR": "Arkansas", "CA": "California",
    "CO": "Colorado", "CT": "Connecticut", "DE": "Delaware", "FL": "Florida", "GA": "Georgia",
    "HI": "Hawaii", "ID": "Idaho", "IL": "Illinois", "IN": "Indiana", "IA": "Iowa",
    "KS": "Kansas", "KY": "Kentucky", "LA": "Louisiana", "ME": "Maine", "MD": "Maryland",
    "MA": "Massachusetts", "MI": "Michigan", "MN": "Minnesota", "MS": "Mississippi",
    "MO": "Missouri", "MT": "Montana", "NE": "Nebraska", "NV": "Nevada", "NH": "New Hampshire",
    "NJ": "New Jersey", "NM": "New Mexico", "NY": "New York", "NC": "North Carolina",
    "ND": "North Dakota", "OH": "Ohio", "OK": "Oklahoma", "OR": "Oregon", "PA": "Pennsylvania",
    "RI": "Rhode Island", "SC": "South Carolina", "SD": "South Dakota", "TN": "Tennessee",
    "TX": "Texas", "UT": "Utah", "VT": "Vermont", "VA": "Virginia", "WA": "Washington",
    "WV": "West Virginia", "WI": "Wisconsin", "WY": "Wyoming"
}

INPUT_CSV = "fuel_prices/fuel.csv"  # Original input file
OUTPUT_CSV = "fuel_prices_geocoded.csv"  # Output file with lat/lon
LOG_FILE = "failed_geocoding.log"  # File to log failed attempts
THREADS = 10  # Number of concurrent threads

# Load existing geocoded data to avoid duplicates
existing_geocoded = {}
if Path(OUTPUT_CSV).exists():
    with open(OUTPUT_CSV, newline='', encoding='utf-8') as outfile:
        reader = csv.DictReader(outfile)
        for row in reader:
            key = f"{row['Truckstop Name']}, {row['Address']}, {row['City']}, {STATE_ABBREVIATIONS.get(row['State'].upper(), row['State'])}, USA"
            if row.get('Latitude') and row.get('Longitude'):
                existing_geocoded[key] = (float(row['Latitude']), float(row['Longitude']))

# Retry decorator for geocoding requests
@retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=2, max=10),
       retry=retry_if_exception_type((requests.RequestException, ValueError)))
def make_geocode_request(url, params=None, headers=None):
    response = requests.get(url, params=params, headers=headers, timeout=10)
    if response.status_code != 200:
        raise ValueError(f"API returned status {response.status_code}")
    data = response.json()
    return data

def geocode_photon(address):
    url = "https://photon.komoot.io/api/"
    params = {'q': address, 'limit': 1} 
    try:
        data = make_geocode_request(url, params=params)
        if 'features' in data and data['features']:
            coords = data['features'][0]['geometry']['coordinates']
            return coords[1], coords[0]  # Latitude, Longitude
    except Exception as e:
        logging.warning(f"Photon failed for {address}: {str(e)}")
    return None, None

def geocode_osm(address):
    url = "https://nominatim.openstreetmap.org/search"
    params = {'q': address, 'format': 'json', 'limit': 1}
    headers = {'User-Agent': 'FuelRouteApp/1.0'}
    try:
        data = make_geocode_request(url, params=params, headers=headers)
        if data:
            return float(data[0]['lat']), float(data[0]['lon'])
    except Exception as e:
        logging.warning(f"OSM failed for {address}: {str(e)}")
    return None, None

def geocode_address(address):
    """Tries multiple geocoders in sequence with retry logic."""
    for geocoder in [geocode_photon, geocode_osm]:  # Removed geocode.xyz due to throttling
        lat, lon = geocoder(address)
        if lat is not None and lon is not None:
            return lat, lon
        time.sleep(1)  # Small delay between geocoder attempts
    return None, None

def process_row(row):
    """Geocode a single row from the CSV, avoiding duplicates."""
    state_abbr = row['State'].strip()
    full_state = STATE_ABBREVIATIONS.get(state_abbr.upper(), state_abbr)

    # Construct full address
    full_address = f"{row['Truckstop Name']}, {row['Address']}, {row['City']}, {full_state}, USA"

    # Check if already geocoded
    if full_address in existing_geocoded:
        lat, lon = existing_geocoded[full_address]
        row['Latitude'] = lat
        row['Longitude'] = lon
        print(f"➡️ Skipped (already geocoded): {full_address} -> {lat}, {lon}")
        return row

    # Try full address first
    lat, lon = geocode_address(full_address)

    # If full address fails, try just address + city + state
    if lat is None or lon is None:
        simpler_address = f"{row['Address']}, {row['City']}, {full_state}, USA"
        lat, lon = geocode_address(simpler_address)
        if lat is not None and lon is not None:
            print(f"✅ Geocoded with simpler address: {simpler_address} -> {lat}, {lon}")
        else:
            # If still fails, try only address
            only_address = f"{row['Address']}, {full_state}, USA"
            lat, lon = geocode_address(only_address)
            if lat is not None and lon is not None:
                print(f"✅ Geocoded with only address: {only_address} -> {lat}, {lon}")

    # Handle success or failure
    if lat is None or lon is None:
        with open(LOG_FILE, 'a', encoding='utf-8') as log_file:
            log_file.write(f"Failed to geocode: {full_address}\n")
        print(f"❌ Failed: {full_address}")
    else:
        row['Latitude'] = lat
        row['Longitude'] = lon
        print(f"✅ Geocoded: {full_address} -> {lat}, {lon}")
    return row

# Main execution with timing
start_time = time.time()

# Read input CSV
with open(INPUT_CSV, newline='', encoding='utf-8') as infile:
    reader = csv.DictReader(infile)
    rows = list(reader)

# Process rows in parallel
with concurrent.futures.ThreadPoolExecutor(max_workers=THREADS) as executor:
    results = list(executor.map(process_row, rows))

# Write the geocoded data to the output file
with open(OUTPUT_CSV, 'w', newline='', encoding='utf-8') as outfile:
    fieldnames = rows[0].keys() | {'Latitude', 'Longitude'}
    writer = csv.DictWriter(outfile, fieldnames=fieldnames)
    writer.writeheader()
    writer.writerows(results)

end_time = time.time()
print(f"\n✅ Geocoding complete in {(end_time - start_time):.2f} seconds. Results saved in {OUTPUT_CSV}")