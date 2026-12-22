# Twiggy Search | Step 3

From the project root with Step 2 installed and the organizer ZIP in Downloads:
    python -m unittest twiggy_catalog.test_catalog twiggy_search.test_api -v
    python -m uvicorn twiggy_search.app:app --reload --port 8001

Open http://127.0.0.1:8001/docs. The wrapper imports backend.main:app and
registers the router. Starting backend.main alone still serves the original API.
For deployment use one composed app. This step needs no new dependencies.

These are provisional internal GET routes pending the expanded challenge contract:
- /restaurants?city=Pune (optional cuisine, q, include_closed, lat, lng)
- /restaurants/R001/menu (closed returns closed=true and no orderable items)
- /dishes?city=Bengaluru&diet=veg&exclude=peanut&min_spice=4&max_total=299&max_eta=30&lat=12.9716&lng=77.5946

GET /dishes searches dish names with q, filters by optional cuisine and paginates
after ETA and allergen checks. Menu takes the same item filters without city,
cuisine or pagination. Repeat exclude for each exact tag. Unsupported fields
are rejected. diet denotes an exact category (jain requires veg and jain_friendly).
For a user who eats everything, use any. No profile enforcement yet.
max_total is inclusive integer INR for a single dish times quantity, without
delivery or other fees. For "under 300" use 299. This is not a cart quote.
ETA is prep + ceil(great-circle km * 60 / 20) with simulated speed 20 km/h,
not road routing. ETA is null without coordinates. is_open is the simulator
flag; hours are displayed only. Treat tags as catalogue declarations only.
No allergy guarantees. Raw descriptions are omitted. No auth, ordering,
checkout, MCP or LLM yet. Revalidate profile and availability at checkout.
The tests use the supplied ZIP as an independent reference, never the intent labels.
