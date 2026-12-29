# Pesca RS

A phone web app: rules, weather, water, moon and fish recorded around a point in Rio Grande do Sul. Personal use.
The hourly workflow of the Kindle dashboard publishes it at `/fishing/`.

- Weather: `build.py` asks WeatherAPI.com about the 46 places in `app/spots.json` (secret `WEATHERAPI_KEY`) and publishes only the forecasts.
  The phone uses the nearest place within 40 km, or asks Open-Meteo for the exact area.
- Map: Google Maps with the secret `GOOGLE_MAPS_KEY`, OpenStreetMap without it. The Google key is visible in the page, as with any website,
  so restrict it in Google Cloud to the site `https://lfrsambaquy.github.io/*` and to "Maps JavaScript API", and cap map loads at 300 a day.
- `app/rules.json`: fishing rules with sources. Change `checked` only after checking them again; after 120 days the app says they are too old.
- `app/species.json`: species people fish for, with their GBIF number. Months are first and last month of the usual season.
- `app/spots.json`: `rules` is the rule area of each place. The three nearest places decide which rules show.
- Fish records come from GBIF, sea and river data from Open-Meteo, piers and ramps from OpenStreetMap. All are called by the phone.

Test: `node fishing/test.mjs`. Preview: `python3 fishing/build.py --sample`, then `python3 -m http.server -d site` and open `/fishing/`.
