#!/usr/bin/env python3
"""Render the Kindle dashboard to a grayscale PNG.

  python3 render.py            live weather: WeatherAPI.com if WEATHERAPI_KEY is set, else Open-Meteo
  python3 render.py --sample   made-up weather, no network
"""
import json, os, re, sys, urllib.error, urllib.parse, urllib.request
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
FONTS = [("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
         ("/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf", "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf")]
HOURS = 12           # hours in the rain chart and looked at by the tip
STORMS_NEARBY = -1   # not a WMO code: WeatherAPI's "thundery outbreaks possible"
BLACK, DARK, MID, LIGHT, WHITE = 0, 70, 150, 210, 255


def sample():
    now = datetime.now().replace(hour=9, minute=0, second=0, microsecond=0)
    rain = [5, 10, 10, 20, 35, 60, 80, 75, 55, 30, 15, 10] + [5] * 12
    temp = [22, 23, 25, 26, 27, 25, 23, 22, 21, 20, 19, 19] + [18] * 12
    return dict(now=now, temp=22, feels=24, code=2,
                hours=[(now + timedelta(hours=i), p, t) for i, (p, t) in enumerate(zip(rain, temp))],
                days=[(now + timedelta(days=i), *d) for i, d in
                      enumerate([(61, 27, 17, 80), (3, 24, 15, 30), (0, 28, 14, 5)])])


class FetchError(Exception):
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
        raise FetchError(f"{name} refused the request: HTTP {e.code} {e.read(300).decode(errors='replace')}")
    except OSError as e:
        raise FetchError(f"Could not reach {name}: {e}")


def fetch(cfg):
    lat, lon = cfg["latitude"], cfg["longitude"]
    key = clean_key(os.environ.get("WEATHERAPI_KEY", ""))
    if key:
        try:
            w = parse_weatherapi(get("WeatherAPI.com", "https://api.weatherapi.com/v1/forecast.json",
                                     dict(key=key, q=f"{lat},{lon}", days=3)))
            print("Weather from WeatherAPI.com")
            return w
        except FetchError as e:
            # "::warning::" shows this on the GitHub run page.
            print(f"::warning::{e} (key has {len(key)} characters). Using Open-Meteo instead.")
    w = parse(get("Open-Meteo", "https://api.open-meteo.com/v1/forecast", dict(
        latitude=lat, longitude=lon, timezone="auto", forecast_days=3, temperature_unit="celsius",
        current="temperature_2m,apparent_temperature,weather_code",
        hourly="precipitation_probability,temperature_2m",
        daily="weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max")))
    print("Weather from Open-Meteo")
    return w


def wmo(code):
    """WeatherAPI.com condition code -> the WMO code describe() understands."""
    if code == 1000: return 0
    if code == 1003: return 2
    if code in (1006, 1009): return 3
    if code in (1030, 1135, 1147): return 45
    if code == 1087: return STORMS_NEARBY
    if code in (1273, 1276, 1279, 1282): return 95
    if code in (1066, 1114, 1117, 1210, 1213, 1216, 1219, 1222, 1225, 1255, 1258): return 71
    if code in (1072, 1150, 1153, 1168, 1171): return 51
    return 61


def parse_weatherapi(d):
    def when(s): return datetime.strptime(s, "%Y-%m-%d %H:%M")
    now = when(d["location"]["localtime"])
    cur, days = d["current"], d["forecast"]["forecastday"]
    hours = [(when(h["time"]), int(h["chance_of_rain"]), round(h["temp_c"])) for day in days for h in day["hour"]]
    return dict(now=now, temp=round(cur["temp_c"]), feels=round(cur["feelslike_c"]),
                code=wmo(cur["condition"]["code"]),
                hours=[h for h in hours if h[0] >= now.replace(minute=0)][:24],
                days=[(datetime.fromisoformat(x["date"]), wmo(x["day"]["condition"]["code"]),
                       round(x["day"]["maxtemp_c"]), round(x["day"]["mintemp_c"]),
                       int(x["day"]["daily_chance_of_rain"])) for x in days])


def parse(d):
    cur, hr, day = d["current"], d["hourly"], d["daily"]
    now = datetime.fromisoformat(cur["time"])
    hours = [(datetime.fromisoformat(t), p or 0, round(c)) for t, p, c in
             zip(hr["time"], hr["precipitation_probability"], hr["temperature_2m"]) if c is not None]
    return dict(now=now, temp=round(cur["temperature_2m"]), feels=round(cur["apparent_temperature"]),
                code=cur["weather_code"],
                hours=[h for h in hours if h[0] >= now.replace(minute=0)][:24],
                days=[(datetime.fromisoformat(t), c, round(hi), round(lo), p or 0) for t, c, hi, lo, p in
                      zip(day["time"], day["weather_code"], day["temperature_2m_max"],
                          day["temperature_2m_min"], day["precipitation_probability_max"])])


def tip(w):
    """The single most useful thing to know for the next 12 hours."""
    hours, icon = w["hours"][:HOURS], describe(w["code"])[1]
    if icon == "rain": return "Raining now: take an umbrella"
    likely = [h for h in hours if h[1] >= 50]
    if likely:
        at = "now" if likely[0] is hours[0] else f"from {likely[0][0]:%H}:00"
        return f"Take an umbrella: rain likely {at}"
    if icon == "storm": return "Storms around: keep an umbrella handy"
    peak = max(hours, key=lambda h: h[1])
    if peak[1] >= 30: return f"Rain possible around {peak[0]:%H}:00"
    warm = max(hours, key=lambda h: h[2])
    if warm[2] >= 30: return f"Hot: up to {warm[2]}°C, drink plenty of water"
    cool = min(hours, key=lambda h: h[2])
    if w["temp"] - cool[2] >= 7: return f"Take a jacket: {cool[2]}°C by {cool[0]:%H}:00"
    return "No rain expected in the next 12 hours"


def cold_alert(w, limit):
    """Text if the next 24 hours reach the limit (config.json: cold_alert_at), else None."""
    t, _, c = min(w["hours"], key=lambda h: h[2])
    if c > limit: return None
    extra = ", freezing" if c <= 0 else ", frost possible" if c <= 3 else ""
    return f"Cold alert: {c}°C around {t:%H}:00{extra}"


def describe(code):
    """WMO weather code -> (label, icon)."""
    if code == STORMS_NEARBY: return "Storms nearby", "storm"
    if code == 0: return "Clear", "sun"
    if code <= 2: return "Partly cloudy", "partly"
    if code == 3: return "Overcast", "cloud"
    if code in (45, 48): return "Fog", "fog"
    if code in (71, 73, 75, 77, 85, 86): return "Snow", "snow"
    if code >= 95: return "Thunderstorm", "storm"
    if code <= 57: return "Drizzle", "rain"
    return "Rain", "rain"


def read_matches(lines):
    """matches.txt -> [(first day, last day, "HH:MM" or None, "home"/"away", opponent)]"""
    found = []
    for raw in lines:
        if not raw.strip() or raw.lstrip().startswith("#"): continue
        try:
            when, rival, side = [x.strip() for x in raw.split("|")][:3]
            m = re.fullmatch(r"(\d{4}-\d\d-\d\d)(?:/(\d\d?))?(?: (\d\d:\d\d))?", when)
            first = last = datetime.strptime(m[1], "%Y-%m-%d").date()
            if m[2]:
                while last.day != int(m[2]):
                    last += timedelta(days=1)
                    if (last - first).days > 7: raise ValueError("bad day range")
            if side not in ("home", "away"): raise ValueError("needs home or away")
            found.append((first, last, m[3], side, rival))
        except (ValueError, TypeError) as e:
            print(f"::warning::Ignored a line in matches.txt: {raw.strip()} ({e})")
    return found


def parse_espn(d, team_id, tz, manual):
    """ESPN fixtures, same shape as read_matches(). ESPN gives unconfirmed matches a
    placeholder day and hour, so for those show no hour, and the day range from matches.txt."""
    found = []
    for e in d["events"]:
        c = e["competitions"][0]
        if c["status"]["type"].get("state") == "post": continue
        us, them = sorted(c["competitors"], key=lambda x: str(x["team"]["id"]) != str(team_id))
        at = datetime.fromisoformat(e["date"].replace("Z", "+00:00")).astimezone(ZoneInfo(tz))
        first, last, time = at.date(), at.date(), f"{at:%H:%M}"
        if not e.get("timeValid", c.get("timeValid", True)):
            time = None
            first, last = next(((m[0], m[1]) for m in manual if m[0] <= first <= m[1]), (first, last))
        found.append((first, last, time, us["homeAway"], them["team"]["displayName"]))
    return found


def next_matches(cfg, now, live=True):
    path = HERE / "matches.txt"
    found = manual = read_matches(path.read_text().splitlines()) if path.exists() else []
    if live and cfg.get("espn_team_id"):
        try:
            found = parse_espn(get("ESPN", "https://site.api.espn.com/apis/site/v2/sports/soccer/all/teams/"
                                   f"{cfg['espn_team_id']}/schedule", dict(fixture="true")),
                               cfg["espn_team_id"], cfg["timezone"], manual)
            print(f"{len(found)} matches from ESPN")
        except (FetchError, KeyError, ValueError, IndexError) as e:
            print(f"::warning::ESPN fixtures failed ({e!r}). Using matches.txt instead.")
    found = [m for m in found if m[1] >= now.date()]
    return sorted(found, key=lambda m: (m[0], m[2] or ""))[:2]


def match_day(first, last, now):
    if first != last:
        return f"{first.day} or {last.day} {last:%b}" if first.month == last.month else f"{first.day} {first:%b} or {last.day} {last:%b}"
    gap = (first - now.date()).days
    return "Today" if gap == 0 else "Tomorrow" if gap == 1 else f"{first:%a}, {first.day} {first:%b}"


def draw_icon(kind, size):
    """Weather icon as a square mask-like image: drawn large, then reduced."""
    import math
    S, cx, cy = 4, 100, 88
    img = Image.new("L", (200 * S, 200 * S), WHITE)
    d = ImageDraw.Draw(img)
    def line(x1, y1, x2, y2):
        d.line([x1 * S, y1 * S, x2 * S, y2 * S], fill=BLACK, width=7 * S)
    def oval(x, y, r, **k):
        d.ellipse([(x - r) * S, (y - r) * S, (x + r) * S, (y + r) * S], **k)
    def sun(x, y, r):
        oval(x, y, r, outline=BLACK, width=7 * S)
        for i in range(8):
            c, s = math.cos(i * math.pi / 4), math.sin(i * math.pi / 4)
            line(x + c * r * 1.35, y + s * r * 1.35, x + c * r * 1.75, y + s * r * 1.75)
    if kind == "sun":
        sun(100, 100, 46)
    else:
        if kind == "partly": sun(cx + 40, cy - 28, 30)
        if kind in ("cloud", "partly"): cy += 14
        for grow, fill in ((7, BLACK), (0, WHITE)):
            for x, y, r in ((-42, 12, 28), (-8, -12, 40), (38, 8, 32)):
                oval(cx + x, cy + y, r + grow, fill=fill)
            d.rounded_rectangle([(cx - 70 - grow) * S, (cy + 4 - grow) * S, (cx + 70 + grow) * S, (cy + 40 + grow) * S],
                                radius=(18 + grow) * S, fill=fill)
        if kind == "rain":
            for x in (-40, 0, 40): line(cx + x, cy + 58, cx + x - 12, cy + 84)
        elif kind == "snow":
            for x in (-40, 0, 40): oval(cx + x, cy + 70, 8, fill=BLACK)
        elif kind == "fog":
            for y in (60, 78): line(cx - 60, cy + y, cx + 60, cy + y)
        elif kind == "storm":
            d.polygon([((cx + x) * S, (cy + y) * S) for x, y in
                       ((8, 50), (-22, 78), (-2, 78), (-14, 104), (24, 70), (4, 70))], fill=BLACK)
    return img.resize((size, size), Image.LANCZOS)


def render(cfg, w, items, matches=()):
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
    def icon(kind, cx, cy, size):
        img.paste(draw_icon(kind, size * S), (int((cx - size / 2) * S), int((cy - size / 2) * S)))
    def band(y, s, inverted=False):
        d.rounded_rectangle([L * S, y * S, R * S, (y + 46) * S], radius=8 * S,
                            fill=BLACK if inverted else WHITE, outline=BLACK, width=2 * S)
        text(L + 16, y + 32, fit(s, 25, R - L - 32, True), 25, True, fill=WHITE if inverted else BLACK)

    L, R = 44, W - 44
    now, alert = w["now"], cold_alert(w, cfg.get("cold_alert_at", 5))

    # Header
    text(L, 64, f"{now:%A}, {now.day} {now:%B}", 32, True)
    text(R, 64, fit(cfg["city"], 24, 230), 24, fill=DARK, anchor="rs")
    line(L, 84, R, 84, 3)

    # Now
    label, kind = describe(w["code"])
    text(L - 6, 204, f"{w['temp']}°C", 120, True)
    text(L, 250, f"{label}, feels like {w['feels']}°C", 27)
    icon(kind, R - 84, 172, 168)

    # Tip, and the cold alert in white on black when there is one
    band(272, tip(w))
    y = 326
    if alert:
        band(y, alert, inverted=True)
        y += 54

    # Three days
    col = (R - L) / 3
    for i, (day, code, high, low, rain) in enumerate(w["days"][:3]):
        x = L + i * col
        if i: line(x - 8, y + 12, x - 8, y + 104, 2, LIGHT)
        icon(describe(code)[1], x + 36, y + 66, 72)
        text(x + 82, y + 34, "Today" if i == 0 else f"{day:%A}", 21, True)
        text(x + 82, y + 68, f"{high}° / {low}°", 25)
        text(x + 82, y + 98, f"Rain {rain}%", 21, fill=DARK)
    y += 118
    line(L, y, R, y, 2, MID)

    # Rain probability: the chart fills the space down to the shopping list
    hours = w["hours"][:HOURS]
    text(L, y + 38, "Chance of rain", 26, True)
    peak = max(hours, key=lambda h: h[1])
    text(R, y + 38, f"Up to {peak[1]}% around {peak[0]:%H}:00" if peak[1] >= 20 else "Unlikely", 24, anchor="rs")
    top, base = y + 72, 612 if matches else 690
    slot = (R - L) / len(hours)
    for i, (t, p, _) in enumerate(hours):
        x = L + i * slot
        h = (base - top) * p / 100
        if h >= 1:
            d.rectangle([(x + 6) * S, (base - h) * S, (x + slot - 6) * S, base * S], fill=BLACK if p >= 50 else MID)
        text(x + slot / 2, base - h - 7, f"{p}", 18, p >= 50, anchor="ms")
        text(x + slot / 2, base + 26, f"{t:%H}h", 20, fill=DARK, anchor="ms")
    line(L, base, R, base, 2)
    if matches:
        line(L, 648, R, 648, 2, MID)
        text(L, 678, f"{cfg['team']}: next matches", 24, True)
        for i, (first, last, time, side, rival) in enumerate(matches):
            my = 709 + i * 31
            text(L, my, match_day(first, last, now), 23)
            text(L + 205, my, time or "to confirm", 23, bool(time), fill=BLACK if time else DARK)
            text(L + 345, my, side.capitalize(), 23)
            text(L + 425, my, fit(rival, 23, R - L - 425, True), 23, True)
    sep = 756 if matches else 736
    line(L, sep, R, sep, 2, MID)

    # Shopping list, two columns of four
    text(L, sep + 42, "Shopping list", 28, True)
    text(R, sep + 42, f"{len(items)} item{'' if len(items) == 1 else 's'}", 26, fill=DARK, anchor="rs")
    rows, col = 4, (R - L) / 2
    y0, step = sep + 88, 42
    shown = items if len(items) <= rows * 2 else items[:rows * 2 - 1]
    for i, it in enumerate(shown):
        x, y = L + (i // rows) * col, y0 + (i % rows) * step
        d.rectangle([x * S, (y - 22) * S, (x + 24) * S, (y + 2) * S], outline=BLACK, width=3 * S)
        text(x + 40, y, fit(it, 28, col - 60), 28)
    if len(shown) < len(items):
        text(L + col + 40, y0 + 3 * step, f"+ {len(items) - len(shown)} more", 26, fill=DARK)
    if not items:
        text(L, y0, "Nothing to buy", 28, fill=DARK)

    text(R, 1006, f"Updated {now:%H:%M}", 18, fill=DARK, anchor="rs")
    return img.resize((cfg["width"], cfg["height"]), Image.LANCZOS)


if __name__ == "__main__":
    cfg = json.loads((HERE / "config.json").read_text())
    items = [s.strip() for s in (HERE / "shopping.txt").read_text().splitlines() if s.strip()]
    try:
        weather = sample() if "--sample" in sys.argv else fetch(cfg)
    except FetchError as e:
        sys.exit(str(e))
    matches = next_matches(cfg, weather["now"], live="--sample" not in sys.argv)
    render(cfg, weather, items, matches).save(HERE / "dashboard.png", optimize=True)
