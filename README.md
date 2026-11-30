# RideMate

A group-ride companion app for motorcycle and car groups. RideMate shows every
member's live position on one shared map, along with every planned stop on the
route, so nobody gets lost and nobody gets left behind.

One rider is the **host**: they plan the ride (start, destination, stops), get a
6-character join code, and are the only person who can start and end the ride.
Everyone else enters the code, reviews the ride details, and joins.

Free and open source. Built in public as a portfolio piece.

## Tech stack

- **Frontend:** Python 3.11+ with [Flet](https://flet.dev)
- **Backend:** Supabase (Postgres + Auth + Realtime + Storage)
- **Maps:** OpenStreetMap raster tiles via `flet-map`
- **Routing:** [OpenRouteService](https://openrouteservice.org) (free key), OSRM public demo as fallback
- **Place search:** [Photon](https://photon.komoot.io) (free, no key)
- **Tests:** pytest

**We deliberately do not use Google Maps**: its terms forbid caching map tiles,
which makes offline navigation impossible, and it is no longer free.

## Setup

### 1. Prerequisites

- Python 3.11 or newer
- A free [Supabase](https://supabase.com) project
- A free [OpenRouteService](https://openrouteservice.org/dev/#/signup) API key

### 2. Clone and install

```bash
git clone https://github.com/<you>/ridemate.git
cd ridemate
pip install -e ".[dev]"
```

### 3. Configure Supabase

In your Supabase project, open the SQL editor and apply
`supabase/migrations/0001_init.sql` (the file's header comment explains how).
It creates every table with row-level security enabled.

### 4. Configure environment

```bash
copy .env.example .env
```

Then fill in `SUPABASE_URL`, `SUPABASE_ANON_KEY` (from Supabase → Project
Settings → API) and `ORS_API_KEY`. `.env` is gitignored — never commit it.

### 5. Run (development, desktop)

```bash
flet run app/main.py
```

Desktop runs are for development convenience only — the target platform is
Android.

### 6. Build for Android

```bash
flet build apk
```

Android permissions (location, foreground service) are declared in
`pyproject.toml` under `[tool.flet]` and applied automatically by
`flet build apk`.

### 7. Tests and lint

```bash
pytest
ruff check .
```

## Project structure

```
app/
  main.py        Flet entry, route-based navigation
  config.py      env-driven settings (pydantic-settings)
  theme.py       dark-theme design tokens
  strings.py     every user-facing string (i18n-ready)
  models/        dataclasses mirroring DB tables
  views/         one file per screen
  components/    reusable widgets
  services/      auth, rides, location, realtime, alerts, maps (all async)
  utils/         haversine, join codes, formatters, validators
tests/           pytest — services and utils, Supabase and HTTP mocked
scripts/         rider simulator and the background-location spike
supabase/
  migrations/    raw SQL migrations (tables + RLS)
```

## Simulating riders

`scripts/simulate_riders.py` spawns fake riders broadcasting positions to a
real ride channel — configurable speeds, one deliberate lagging rider, one
rider who drops offline and reconnects. With two physical devices, this is
how the other eight riders are tested.

## Attribution (legally required)

- Map tiles © [OpenStreetMap](https://www.openstreetmap.org/copyright)
  contributors, available under the Open Database License.
- Routing by [OpenRouteService](https://openrouteservice.org) (HeiGIT, University of
  Heidelberg). The Live Ride screen and About screen repeat this attribution
  in-app; it must never be removed.

## License

MIT