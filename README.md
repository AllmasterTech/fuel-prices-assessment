# Fuel Route Planner

A Django API that plans a driving route between two places in the USA and returns the most cost-effective
places to refuel, the total fuel cost, and a map.

- Vehicle range: 500 miles. Fuel economy: 10 miles per gallon.
- One routing API call per new route, none when it is cached.
- New routes take about 0.5 to 1.3 s, nearly all of it waiting for the routing service. Repeats take 5 to 50 ms.
  The first request after startup and street addresses take about 2 s.

![Route map from New York to Los Angeles with six fuel stops](docs/map.jpg)

## Quick start

Requires Python 3.12 or newer.

```bash
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
python manage.py import_places
python manage.py import_stations
python manage.py runserver
```

With [uv](https://docs.astral.sh/uv/), run `make setup` and then `make run`.

Then open:

- API: <http://localhost:8000/api/v1/route-plan/?start=Chicago,%20IL&finish=Dallas,%20TX>
- Map: <http://localhost:8000/map/?start=Chicago,%20IL&finish=Dallas,%20TX>
- Docs: <http://localhost:8000/api/docs/>

`postman_collection.json` contains ready-made requests.

## API

`GET /api/v1/route-plan/?start=<place>&finish=<place>`

A place can be a city and state, a ZIP code, a street address, or `latitude,longitude`.

```json
{
  "start": {"query": "Chicago, IL", "name": "Chicago, IL", "coordinates": {"latitude": 41.85, "longitude": -87.68615}},
  "finish": {"query": "Dallas, TX", "name": "Dallas, TX", "coordinates": {"latitude": 32.7673, "longitude": -96.7776}},
  "summary": {
    "distance_miles": 964.5, "duration_hours": 17.1, "fuel_stop_count": 2,
    "total_gallons": "96.445", "total_fuel_cost": "297.68", "currency": "USD"
  },
  "starting_fuel": {"reference_station": {}, "price_per_gallon": "...", "gallons": "...", "cost": "..."},
  "fuel_stops": [
    {"order": 1, "station": {}, "route_position": {}, "mile": 0.0, "on_route": true,
     "price_per_gallon": "...", "gallons": "...", "cost": "..."}
  ],
  "map_url": "http://localhost:8000/map/?start=Chicago%2C+IL&finish=Dallas%2C+TX",
  "route": {"type": "Feature", "geometry": {"type": "LineString", "coordinates": []}}
}
```

Errors share one shape: `{"error": {"code", "message", "details"}}`.

| Status | Codes |
|---|---|
| 400 | `invalid_request`, `location_not_found`, `location_outside_usa`, `identical_locations` |
| 422 | `route_not_found`, `no_feasible_fuel_plan` |
| 429 | `throttled` |
| 503 | `upstream_unavailable`, `station_data_missing` |

## How it works

1. **Locate** the start and finish. Cities and ZIP codes come from a local GeoNames table. Street addresses and
   coordinates use Nominatim, which also confirms the place is in the USA.
2. **Route** with one OSRM call that returns the geometry and the highway names.
3. **Find stations** within 10 miles of the route with an R-tree (Shapely `STRtree`), then measure exact distances.
4. **Match highways.** Station addresses look like "I-44, EXIT 283". If that highway is part of the route nearby,
   the station is on the route. Otherwise it carries an estimated detour charge.
5. **Choose stops** with an exact dynamic program.

### The fuel planner

Between two consecutive stops, an optimal plan either leaves with a full tank or arrives with an empty one, so two
values per station are enough. This is lot sizing with inventory bounds and fixed costs, and runs in O(n·m), where
m is the number of stations within one tank of each other.

A $10 charge per stop guides the choice, because the cheapest plan on paper stops far too often. It is not part of
the reported cost. Measured on the supplied prices:

| Route | No stop charge | $10 stop charge | All fuel at the corridor's average price |
|---|---|---|---|
| New York to Los Angeles | $850.34, 15 stops | **$857.29, 6 stops** | $979 |
| Seattle to Miami | $1,029.48, 21 stops | **$1,042.50, 7 stops** | $1,103 |
| Chicago to Dallas | $290.10, 8 stops | **$297.68, 2 stops** | $319 |

## Assumptions

- The tank starts empty and is filled at the cheapest station within 10 miles of the start, or the nearest station
  if none is that close. Total gallons therefore always equal miles divided by 10.
- The price of a station listed several times is the median of its distinct prices.
- Canadian rows in the price file are skipped.
- Stations are located by city, because their addresses are highway exits rather than street addresses. Stops are
  shown at the nearest point on the route. Detour miles affect which stations are chosen, not the reported cost.
- A plan may use the full 500 miles. Set `FUEL_RESERVE_MILES` to keep a margin.

## Limitations

- The price file has only eight California stations, all in the far southeast, so some West Coast trips, such as
  Portland to San Diego, have no feasible plan. The API returns 422 and names the gap.
- OSRM uses a car profile and may route through Canada where that is faster, as between Detroit and Buffalo.
- OSRM and Nominatim are shared public servers. For production, host them and point `OSRM_BASE_URL` and
  `NOMINATIM_BASE_URL` at your own.
- Caches and the station index live in each process. Restart the server after re-importing. Use a shared cache such
  as Redis when running several workers.

## Development

```bash
make test
make lint
make format
```

To run the checks before each commit, use `uvx pre-commit install`.

The planner is checked with Hypothesis against an independent exhaustive solver, and the station search against
brute force. External services are mocked in tests.

## Project structure

```
config/      settings and URLs
common/      geometry, HTTP client, errors, highway parsing
locations/   places data and geocoding
stations/    price import and R-tree station index
planner/     routing, stop selection, fuel optimizer, API and map
tests/       test suite
data/        fuel prices and GeoNames places
```

## Configuration

Everything has a default. To change a value, copy `.env.example` to `.env`, edit it, and run
`uv run --env-file .env python manage.py runserver`, or export the variable in your shell.

| Variable | Default |
|---|---|
| `DJANGO_SECRET_KEY` | random per process |
| `DJANGO_DEBUG` | `false` |
| `DJANGO_ALLOWED_HOSTS` | `localhost,127.0.0.1,[::1]` |
| `STOP_PENALTY_USD` | `10` |
| `CORRIDOR_MILES` | `10` |
| `FUEL_RESERVE_MILES` | `0` |
| `API_THROTTLE_RATE` | `60/min` |
| `HTTP_USER_AGENT` | `fuel-route-planner/1.0` |

## Credits

Routing by [OSRM](https://project-osrm.org). Map data © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright).
Places by [GeoNames](https://www.geonames.org), CC BY 4.0.
