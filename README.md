# Kindle dashboard

A family screen for a Kindle's web browser, with three pages: Home (weather and alerts), the team, and the shopping list.
GitHub Actions rebuilds it about once an hour and publishes it with GitHub Pages.

- `shopping.txt`: one item per line. Saving a change rebuilds the pages. Ticks are kept only on the device where they were tapped.
- `config.json`: city, coordinates, temperature (°C) for the cold alert, team and its competitions on ESPN.
- `matches.txt`: used if ESPN fails, and for the possible days of matches without a confirmed date.
- `WEATHERAPI_KEY` repository secret: weather from WeatherAPI.com. Without it, Open-Meteo is used.
- Home changes with the hour: today until 11:00, now until 18:00, then tomorrow.
- Preview with made-up weather: `python3 build.py --sample`, then open `site/index.html`.
