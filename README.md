# RideMate

Plan a group ride, share a six-character join code and follow the group on a map. The host sets the route and stops, starts the ride and ends the session. Other riders join with the code.

## Run locally

Use Python 3.11 or newer. In an activated virtual environment, run the following commands.

```sh
git clone https://github.com/sarthak-135/Ride-Mate-GPS.git
cd Ride-Mate-GPS
python -m pip install -e ".[dev]"
```

Copy [.env.example](.env.example) to `.env` if you do not already have one. For a local preview, set `OFFLINE_MODE=true` in `.env` to skip sign-in. Map tiles and routing can still require internet access.

```sh
flet run app/main.py
```

## Connect a group

1. Create a Supabase project. Apply the [SQL migrations](supabase/migrations) to a new project in order, from `0001_init.sql` through `0004_quick_comms.sql`. Check which migrations have run before updating an existing project.
2. In the root `.env`, set `OFFLINE_MODE=false`, `SUPABASE_URL` and `SUPABASE_ANON_KEY`. Keep service-role credentials out of the client.
3. Optionally set `ORS_API_KEY` for OpenRouteService. Routing can fall back to OSRM. The default tile template uses Esri World Street Map.
4. Restart the app and use two test accounts to create and join a ride. Share location only with participants who have agreed to the test.

## Development

| Path | Purpose |
| --- | --- |
| [app/main.py](app/main.py) | Flet entry point and navigation |
| [app/views](app/views) and [app/components](app/components) | Screens and shared widgets |
| [app/services](app/services) | Authentication, rides, live updates, location and maps |
| [app/models](app/models) and [app/utils](app/utils) | Data models, codes, formatting and distance helpers |
| [scripts](scripts) | Background location experiment and rider simulator |
| [tests](tests) | Service and utility tests |

Run `python -m pytest` and `ruff check .` from the root. See the [verification checklist](PROJECT_STATUS.md) for device and group tests.

## Android

Use `flet build apk` with an Android build environment. Review the location permissions in [pyproject.toml](pyproject.toml) and check the permission prompts on a physical device before distributing a build.

## Attribution

- Default basemap powered by Esri. Keep the configured provider’s credits visible.

- Map data © [OpenStreetMap](https://www.openstreetmap.org/copyright)
  contributors, available under the Open Database License.
- Routing by [OpenRouteService](https://openrouteservice.org) (HeiGIT, University of
  Heidelberg). The Live Ride screen and About screen repeat this attribution
  in-app; it must never be removed.

## License

MIT
