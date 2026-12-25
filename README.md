# Kindle dashboard

Weather, chance of rain and a shopping list, rendered as an e-ink friendly image.
GitHub Actions rebuilds it hourly and publishes it with GitHub Pages.

- `shopping.txt`: one item per line. Saving a change rebuilds the page.
- `config.json`: city, coordinates and screen size.
- `WEATHERAPI_KEY` repository secret: weather from WeatherAPI.com. Without it, Open-Meteo is used.
- Preview locally with made-up weather: `./build_site.sh --sample`, then open `site/index.html`.
