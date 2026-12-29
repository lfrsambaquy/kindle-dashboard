# Kindle dashboard

A family screen for a Kindle's web browser. Home has the weather in brief, five buttons, alerts and the dollar.
The buttons open Weather, News, Markets, the team and the shopping list. GitHub Actions rebuilds everything about
once an hour and publishes it with GitHub Pages, which is public.

- Shopping list: an iPhone Shortcut sends the open items of a Reminders list to the workflow (input `shopping`:
  the word `LIST`, then one item per line), which saves them in `shopping.txt`. Ticks are kept only on the
  device where they were tapped.
- `config.json`: city, coordinates, temperature (°C) for the cold alert, team and its competitions on ESPN,
  news feeds (`skip` drops headlines with those words), and the Ibovespa shares. B3 changes that list in January, May and September.
- `matches.txt`: used if ESPN fails, and for the possible days of matches without a confirmed date.
- `WEATHERAPI_KEY` repository secret: weather from WeatherAPI.com. Without it, Open-Meteo is used.
- Home changes with the hour: today until 11:00, now until 18:00, then tomorrow.
- Preview with made-up weather: `python3 build.py --sample`, then open `site/index.html`.
- `fishing/`: a separate phone app for fishing in Rio Grande do Sul, published at `/fishing/`. See `fishing/README.md`.
