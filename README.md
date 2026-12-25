# Kindle dashboard

Weather, chance of rain and the next football matches, rendered as an e-ink friendly image.
GitHub Actions rebuilds it hourly and publishes it with GitHub Pages.

- Football: the next two matches come from ESPN's public feed (`espn_team_id` in `config.json`).
- `matches.txt`: used if ESPN fails, and for the possible days of matches without a confirmed date.
- `config.json`: city, coordinates, image size, and the temperature (°C) that triggers the cold alert.
- `WEATHERAPI_KEY` repository secret: weather from WeatherAPI.com. Without it, Open-Meteo is used.
- Preview locally with made-up weather: `./build_site.sh --sample`, then open `site/index.html`.
