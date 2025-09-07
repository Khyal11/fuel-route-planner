# Fuel Route Planner

A Django web app that plans a road route and suggests optimal fuel stops based on price data. It geocodes start and end locations, fetches route distance using OpenRouteService, and selects the cheapest stations along the way using the provided CSV dataset.

## Features
- Geocode locations via OpenStreetMap Nominatim
- Route distance via OpenRouteService
- Optimal fuel stop selection using a CSV of station prices
- Simple web UI with results page and error handling
- CLI example script (`testing.py`) to run without the web UI

## Tech Stack
- Django 3.2
- requests
- python-decouple (environment variables)
- djangorestframework (future API growth)

## Prerequisites
- Python 3.10+
- An OpenRouteService API key (free tier available)
- CSV data file with station info at `fuel_prices/fuel_prices_geocoded.csv`

Expected CSV columns:
- `Latitude`
- `Longitude`
- `Retail Price`
- `Truckstop Name`
- `City`
- `State`

## Project Structure (high-level)
- `fuelroute/` — Django project
- `routing/` — App with views, URLs, and templates
- `fuel_prices/` — CSV data files
- `testing.py` — CLI example to test logic without web UI

## Setup
1. Clone or download this repository.
2. Create and activate a virtual environment.
   - Windows (PowerShell):
     ```powershell
     py -3 -m venv .venv
     .\.venv\Scripts\Activate.ps1
     ```
3. Install dependencies:
   ```powershell
   pip install -r requirements.txt
   ```
4. Create your `.env` from the example and fill values:
   ```powershell
   Copy-Item .env.example .env
   ```
   Then edit `.env` and set:
   - `SECRET_KEY` — any random string for local dev
   - `DEBUG=True` for local dev
   - `ALLOWED_HOSTS=127.0.0.1,localhost`
   - `MAP_API_KEY` — your OpenRouteService API key
5. Ensure you have the CSV file at `fuel_prices/fuel_prices_geocoded.csv` with the expected headers.
6. Run migrations:
   ```powershell
   python manage.py migrate
   ```

## Run the Web App
```powershell
python manage.py runserver
```
Open http://127.0.0.1:8000/ and submit start/end locations.

## CLI Example (Optional)
You can test the logic without the web server using `testing.py`:
```powershell
python testing.py
```
You’ll be prompted for start and end locations in the console.

## Configuration
Configuration is via environment variables loaded from `.env`:
- **SECRET_KEY**: Django secret key
- **DEBUG**: `True` or `False`
- **ALLOWED_HOSTS**: Comma-separated list (e.g., `127.0.0.1,localhost`)
- **MAP_API_KEY**: OpenRouteService API key

## Deployment Notes
- Set `DEBUG=False` and provide a strong `SECRET_KEY`
- Set `ALLOWED_HOSTS` to your domain(s)
- Consider configuring a production-ready server (gunicorn/uvicorn + reverse proxy)
- Protect or replace the default SQLite with a managed database

## Troubleshooting
- "Route not found": ensure `MAP_API_KEY` is valid and locations are valid; check network connectivity
- "Could not fetch coordinates": Nominatim may throttle; try different queries (e.g., add state), or add retry/backoff logic if needed
- "CSV file not found": verify `fuel_prices/fuel_prices_geocoded.csv` exists

## Contributing
- Fork the repo
- Create a branch for your feature/fix
- Open a PR with a clear description
