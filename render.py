#!/usr/bin/env python3
"""Render the Kindle dashboard to a grayscale PNG.

  python3 render.py            live weather: WeatherAPI.com if WEATHERAPI_KEY is set, else Open-Meteo
  python3 render.py --sample   made-up weather, no network
"""
import json, os, re, sys, urllib.error, urllib.parse, urllib.request
from datetime import datetime, timedelta
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
FONTS = [("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
         ("/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf", "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf")]
HOURS = 12
BLACK, DARK, MID, LIGHT, WHITE = 0, 70, 150, 210, 255


def sample():
    now = datetime.now().replace(hour=9, minute=0, second=0, microsecond=0)
    rain = [5, 10, 10, 20, 35, 60, 80, 75, 55, 30, 15, 10]
    return dict(now=now, temp=22, code=2, high=27, low=17,
                hours=[(now + timedelta(hours=i), p) for i, p in enumerate(rain)])


class WeatherError(Exception):
    pass


def clean_key(raw):
    """Accept the bare key, or a whole request address pasted by mistake."""
    m = re.search(r"key=([^&\s\"']+)", raw)
    return m.group(1) if m else raw.split("&")[0].strip().strip("\"'").strip()


def get(name, url, params):
    # Never print the URL: it can contain the API key.
    try:
        with urllib.request.urlopen(url + "?" + urllib.parse.urlencode(params), timeout=30) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        raise WeatherError(f"{name} refused the request: HTTP {e.code} {e.read(300).decode(errors='replace')}")
    except OSError as e:
        raise WeatherError(f"Could not reach {name}: {e}")


def fetch(cfg):
    lat, lon = cfg["latitude"], cfg["longitude"]
    key = clean_key(os.environ.get("WEATHERAPI_KEY", ""))
    if key:
        try:
            w = parse_weatherapi(get("WeatherAPI.com", "https://api.weatherapi.com/v1/forecast.json",
                                     dict(key=key, q=f"{lat},{lon}", days=3)))
            print("Weather from WeatherAPI.com")
            return w
        except WeatherError as e:
            # "::warning::" shows this on the GitHub run page.
            print(f"::warning::{e} (key has {len(key)} characters). Using Open-Meteo instead.")
    w = parse(get("Open-Meteo", "https://api.open-meteo.com/v1/forecast", dict(
        latitude=lat, longitude=lon, timezone="auto", forecast_days=2, temperature_unit="celsius",
        current="temperature_2m,weather_code", hourly="precipitation_probability",
        daily="temperature_2m_max,temperature_2m_min")))
    print("Weather from Open-Meteo")
    return w


def wmo(code):
    """WeatherAPI.com condition code -> the WMO code describe() understands."""
    if code == 1000: return 0
    if code == 1003: return 2
    if code in (1006, 1009): return 3
    if code in (1030, 1135, 1147): return 45
    if code in (1087, 1273, 1276, 1279, 1282): return 95
    if code in (1066, 1114, 1117, 1210, 1213, 1216, 1219, 1222, 1225, 1255, 1258): return 71
    if code in (1072, 1150, 1153, 1168, 1171): return 51
    return 61


def parse_weatherapi(d):
    def when(s): return datetime.strptime(s, "%Y-%m-%d %H:%M")
    now = when(d["location"]["localtime"])
    days = d["forecast"]["forecastday"]
    hours = [(when(h["time"]), int(h["chance_of_rain"])) for day in days for h in day["hour"]]
    return dict(now=now, temp=round(d["current"]["temp_c"]), code=wmo(d["current"]["condition"]["code"]),
                high=round(days[0]["day"]["maxtemp_c"]), low=round(days[0]["day"]["mintemp_c"]),
                hours=[h for h in hours if h[0] >= now.replace(minute=0)][:HOURS])


def parse(d):
    now = datetime.fromisoformat(d["current"]["time"])
    start = now.replace(minute=0)
    hours = [(datetime.fromisoformat(t), p or 0) for t, p in
             zip(d["hourly"]["time"], d["hourly"]["precipitation_probability"])]
    return dict(now=now, temp=round(d["current"]["temperature_2m"]), code=d["current"]["weather_code"],
                high=round(d["daily"]["temperature_2m_max"][0]), low=round(d["daily"]["temperature_2m_min"][0]),
                hours=[h for h in hours if h[0] >= start][:HOURS])


def describe(code):
    """WMO weather code -> (label, icon)."""
    if code == 0: return "Clear", "sun"
    if code <= 2: return "Partly cloudy", "partly"
    if code == 3: return "Overcast", "cloud"
    if code in (45, 48): return "Fog", "fog"
    if code in (71, 73, 75, 77, 85, 86): return "Snow", "snow"
    if code >= 95: return "Thunderstorm", "storm"
    if code <= 57: return "Drizzle", "rain"
    return "Rain", "rain"


def render(cfg, w, items):
    # Draw on a 758x1024 grid at 2x, then resize to the panel for smooth edges.
    W, H, S = 758, 1024, 2
    img = Image.new("L", (W * S, H * S), WHITE)
    d = ImageDraw.Draw(img)
    reg, bold = next((f for f in FONTS if Path(f[0]).exists()), (None, None))
    if not reg:
        sys.exit("No font found: install fonts-dejavu-core")

    def font(size, b=False): return ImageFont.truetype(bold if b else reg, size * S)
    def text(x, y, s, size, b=False, fill=BLACK, anchor="ls"):
        d.text((x * S, y * S), s, font=font(size, b), fill=fill, anchor=anchor)
    def fit(s, size, width, b=False):
        f = font(size, b)
        if f.getlength(s) <= width * S: return s
        while s and f.getlength(s + "…") > width * S: s = s[:-1]
        return s.rstrip() + "…"
    def line(x1, y1, x2, y2, width=2, fill=BLACK):
        d.line([x1 * S, y1 * S, x2 * S, y2 * S], fill=fill, width=width * S)
    def oval(cx, cy, r, **k):
        d.ellipse([(cx - r) * S, (cy - r) * S, (cx + r) * S, (cy + r) * S], **k)

    def sun(cx, cy, r):
        import math
        oval(cx, cy, r, outline=BLACK, width=6 * S)
        for i in range(8):
            a = i * math.pi / 4
            line(cx + math.cos(a) * r * 1.35, cy + math.sin(a) * r * 1.35,
                 cx + math.cos(a) * r * 1.75, cy + math.sin(a) * r * 1.75, 6)
    def cloud(cx, cy):
        for grow, fill in ((6, BLACK), (0, WHITE)):
            for x, y, r in ((-42, 12, 28), (-8, -12, 40), (38, 8, 32)):
                oval(cx + x, cy + y, r + grow, fill=fill)
            d.rounded_rectangle([(cx - 70 - grow) * S, (cy + 4 - grow) * S, (cx + 70 + grow) * S, (cy + 40 + grow) * S],
                                radius=(18 + grow) * S, fill=fill)
    def icon(kind, cx, cy):
        if kind == "sun": return sun(cx, cy, 40)
        if kind == "partly": sun(cx + 38, cy - 24, 28)
        cloud(cx, cy)
        if kind == "rain":
            for x in (-40, 0, 40): line(cx + x, cy + 58, cx + x - 12, cy + 84, 6)
        elif kind == "snow":
            for x in (-40, 0, 40): oval(cx + x, cy + 70, 7, fill=BLACK)
        elif kind == "fog":
            for y in (60, 76): line(cx - 60, cy + y, cx + 60, cy + y, 6)
        elif kind == "storm":
            d.polygon([(int((cx + x) * S), int((cy + y) * S)) for x, y in
                       ((8, 50), (-22, 78), (-2, 78), (-14, 104), (24, 70), (4, 70))], fill=BLACK)

    L, R = 44, W - 44
    # Header
    now = w["now"]
    text(L, 78, f"{now:%A}, {now.day} {now:%B}", 34, True)
    text(L, 114, fit(cfg["city"], 24, R - L), 24, fill=DARK)
    line(L, 138, R, 138, 3)

    # Weather
    label, kind = describe(w["code"])
    text(L - 6, 278, f"{w['temp']}°C", 128, True)
    text(L, 326, label, 28)
    text(L + 250, 326, f"High {w['high']}°C   Low {w['low']}°C", 28, fill=DARK)
    icon(kind, R - 90, 220)
    line(L, 362, R, 362, 2, MID)

    # Rain probability
    text(L, 408, "Chance of rain", 28, True)
    peak_t, peak = max(w["hours"], key=lambda h: h[1])
    note = f"Up to {peak}% around {peak_t:%H}:00" if peak >= 20 else "Unlikely"
    text(R, 408, note, 26, fill=BLACK, anchor="rs")
    top, base = 458, 578
    slot = (R - L) / len(w["hours"])
    for i, (t, p) in enumerate(w["hours"]):
        x = L + i * slot
        h = (base - top) * p / 100
        if h >= 1:
            d.rectangle([(x + 6) * S, (base - h) * S, (x + slot - 6) * S, base * S], fill=BLACK if p >= 50 else MID)
        text(x + slot / 2, base - h - 7, f"{p}", 18, p >= 50, anchor="ms")
        text(x + slot / 2, base + 27, f"{t:%H}h", 20, fill=DARK, anchor="ms")
    line(L, base, R, base, 2)
    line(L, 632, R, 632, 2, MID)

    # Shopping list, two columns of six
    text(L, 680, "Shopping list", 28, True)
    text(R, 680, f"{len(items)} item{'' if len(items) == 1 else 's'}", 26, fill=DARK, anchor="rs")
    rows, col = 6, (R - L) / 2
    shown = items if len(items) <= rows * 2 else items[:rows * 2 - 1]
    for i, it in enumerate(shown):
        x, y = L + (i // rows) * col, 728 + (i % rows) * 45
        d.rectangle([x * S, (y - 22) * S, (x + 24) * S, (y + 2) * S], outline=BLACK, width=3 * S)
        text(x + 40, y, fit(it, 28, col - 60), 28)
    if len(shown) < len(items):
        text(L + col + 40, 728 + 5 * 45, f"+ {len(items) - len(shown)} more", 26, fill=DARK)
    if not items:
        text(L, 728, "Nothing to buy", 28, fill=DARK)

    text(R, 1000, f"Updated {now:%H:%M}", 18, fill=DARK, anchor="rs")
    return img.resize((cfg["width"], cfg["height"]), Image.LANCZOS)


if __name__ == "__main__":
    cfg = json.loads((HERE / "config.json").read_text())
    items = [s.strip() for s in (HERE / "shopping.txt").read_text().splitlines() if s.strip()]
    try:
        weather = sample() if "--sample" in sys.argv else fetch(cfg)
    except WeatherError as e:
        sys.exit(str(e))
    render(cfg, weather, items).save(HERE / "dashboard.png", optimize=True)
