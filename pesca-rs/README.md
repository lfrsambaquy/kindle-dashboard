# Pesca RS

A phone web app in Portuguese for fishing in Rio Grande do Sul: pesque e pague ponds, open water, fish and baits, weather, moon and rules.
Personal use. No paid service and no Google key: the map is OpenStreetMap, and buttons open Google Maps.

This folder is a whole project. It belongs at the root of its own repository, where `.github/workflows/publish.yml` publishes it with GitHub Pages
(Settings > Pages > Source: GitHub Actions).

- `app/ponds.json`: the ponds. `phone`, `open`, `price`, `rules` and `fish` are left out when no source had them. `closed`: weekdays it closes (0 is Sunday);
  leave it out when unknown. `sport`: fish that must go back to the water. Coordinates are the town or district, so distances are approximate.
- `app/species.json`: the fish. `where`: `pp` (pesque e pague), `rio`, `mar`. Fish that are not native show only for ponds that stock them.
  `src` is the source of the bait advice; without it the app says it is general guidance.
- `app/rules.json`: rules with sources. Change `checked` only after checking them again; after 120 days the app says they are too old.
- `app/spots.json`: open-water reference points. `rules` is the rule area; the three nearest points decide which rules show.
- Weather: with the optional secret `WEATHERAPI_KEY`, `build.py` publishes hourly forecasts for the towns in `spots.json`, never the key.
  Without it the phone asks Open-Meteo.
- The phone also calls GBIF (fish records), Open-Meteo (sea and rivers) and OpenStreetMap (more places), with a rounded position.

Test: `node test.mjs`. Preview: `python3 build.py --sample`, then `python3 -m http.server -d site`.
