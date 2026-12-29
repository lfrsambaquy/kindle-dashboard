#!/usr/bin/env python3
"""Build the fishing app into site/fishing/. Run it after ../build.py, which empties site/.

  python3 fishing/build.py            weather from WeatherAPI.com when WEATHERAPI_KEY is set
  python3 fishing/build.py --sample   made-up weather, no network

The WeatherAPI key stays here: only the forecasts are published. Without them the phone asks Open-Meteo.
"""
import json, math, os, re, shutil, sys, time, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE.parent / "site" / "fishing"
FIELDS = dict(t="time_epoch", temp="temp_c", rain="precip_mm", pop="chance_of_rain", wind="wind_kph", gust="gust_kph",
              dir="wind_degree", hpa="pressure_mb", cloud="cloud")


def forecast(key, spot):
    q = urllib.parse.urlencode(dict(key=key, q=f"{spot['lat']},{spot['lng']}", days=3))
    try:
        with urllib.request.urlopen(f"https://api.weatherapi.com/v1/forecast.json?{q}", timeout=10) as r:
            hours = [h for d in json.load(r)["forecast"]["forecastday"] for h in d["hour"]]
        return {k: [h[f] for h in hours] for k, f in FIELDS.items()}
    except (OSError, ValueError, KeyError, TypeError) as e:   # never print the URL: it has the key
        print(f"::warning::Fishing weather, {spot['town']}: {getattr(e, 'code', '') or type(e).__name__}")


def sample():
    start = int(time.time()) // 86400 * 86400 + 3 * 3600 - 86400
    wave = lambda i, mid, size: round(mid + size * math.sin((i - 9) * math.pi / 12), 1)
    n = range(96)
    return dict(t=[start + i * 3600 for i in n], temp=[wave(i, 22, 6) for i in n], rain=[0.4 if i % 11 == 0 else 0 for i in n],
                pop=[i * 7 % 60 for i in n], wind=[wave(i, 14, 6) for i in n], gust=[wave(i, 24, 8) for i in n],
                dir=[(i * 10) % 360 for i in n], hpa=[wave(i, 1014, 3) for i in n], cloud=[i * 13 % 100 for i in n])


def main():
    shutil.rmtree(OUT, ignore_errors=True)
    shutil.copytree(HERE / "app", OUT)
    maps = os.environ.get("GOOGLE_MAPS_KEY", "").strip()
    if maps and not re.fullmatch(r"[\w-]{20,80}", maps):
        print("::warning::GOOGLE_MAPS_KEY does not look like a key. Using OpenStreetMap.")
        maps = ""
    (OUT / "config.js").write_text(f"window.CONFIG = {json.dumps(dict(mapsKey=maps))};\n")

    def save(found, **extra):
        (OUT / "weather.json").write_text(json.dumps(dict(built=int(time.time()), spots=found, **extra), separators=(",", ":")))
    save({})   # the app works without it, so publish even if the weather below fails
    spots = json.loads((HERE / "app" / "spots.json").read_text())
    if "--sample" in sys.argv:
        return save({s["town"]: sample() for s in spots}, sample=True)
    raw = os.environ.get("WEATHERAPI_KEY", "")   # the bare key, or a whole address pasted by mistake, as in ../render.py
    key = (re.search(r"key=([^&\s\"']+)", raw) or re.match(r"\s*[\"']?([^&\s\"']*)", raw)).group(1)
    first = forecast(key, spots[0]) if key else None
    if first:   # one try before asking for the rest
        with ThreadPoolExecutor(4) as pool:
            found = dict(zip((s["town"] for s in spots), [first, *pool.map(lambda s: forecast(key, s), spots[1:])]))
        save({k: v for k, v in found.items() if v})
        print("Fishing weather:", sum(map(bool, found.values())), "of", len(spots), "places")
    else:
        print("Fishing weather: none, phones will use Open-Meteo")


if __name__ == "__main__":
    main()
