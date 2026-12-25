#!/usr/bin/env python3
"""Data and drawings for the Kindle dashboard. build.py turns them into the web pages."""
import json, os, re, sys, urllib.error, urllib.parse, urllib.request
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
FONTS = [("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
         ("/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf", "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf")]
HOURS = 12           # hours in the rain chart and looked at by the tip
COMPASS = ("N", "NE", "E", "SE", "S", "SW", "W", "NW")
STORMS_NEARBY = -1   # not a WMO code: WeatherAPI's "thundery outbreaks possible"
BLACK, DARK, MID, LIGHT, WHITE = 0, 70, 150, 210, 255


def sample():
    now = datetime.now().replace(hour=9, minute=0, second=0, microsecond=0)
    rain = [5, 10, 10, 20, 35, 60, 80, 75, 55, 30, 15, 10] + [5] * 12
    temp = [22, 23, 25, 26, 27, 25, 23, 22, 21, 20, 19, 19] + [18] * 12
    return dict(now=now, temp=22, feels=24, code=2, wind=14, wind_dir="SE", humidity=68,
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
        current="temperature_2m,apparent_temperature,weather_code,"
                "wind_speed_10m,wind_direction_10m,relative_humidity_2m",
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
                wind=round(cur["wind_kph"]), wind_dir=cur["wind_dir"], humidity=round(cur["humidity"]),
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
                wind=round(cur["wind_speed_10m"]), wind_dir=COMPASS[round(cur["wind_direction_10m"] / 45) % 8],
                humidity=round(cur["relative_humidity_2m"]),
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


def clothes(high, low):
    if high >= 26: return "light clothes" if low >= 15 else "light clothes, jacket early"
    if high >= 19: return "light jacket"
    if high >= 12: return "warm jacket"
    return "heavy coat"


def briefing(w):
    """Two lines that depend on the hour: today in the morning, now in the daytime, tomorrow in the evening."""
    now = w["now"]
    if 11 <= now.hour < 18:
        later = next((h for h in w["hours"] if h[0].hour == 20), None)
        return tip(w), f"At 20:00: {later[2]}°C, {later[1]}% chance of rain" if later else ""
    i = 1 if now.hour >= 18 and len(w["days"]) > 1 else 0
    day, _, high, low, rain = w["days"][i]
    likely = [h for h in w["hours"] if h[0].date() == day.date() and h[0].hour >= 6 and h[1] >= 50]
    if likely: umbrella = f"Umbrella: rain likely from {likely[0][0]:%H}:00"
    elif rain >= 50: umbrella = f"Keep an umbrella handy: {rain}% chance of rain"
    else: umbrella = "No umbrella needed"
    return f"{'Tomorrow' if i else 'Today'}: {high}° / {low}°, {clothes(high, low)}", umbrella


def match_alert(team, matches, now):
    """Match today, or tomorrow once it is evening. Only for matches with a confirmed day."""
    for first, last, time, side, rival in matches:
        gap = (first - now.date()).days
        if first == last and (gap == 0 or gap == 1 and now.hour >= 18):
            return f"{team} {'tomorrow' if gap else 'today'}{' ' + time if time else ''}: {rival} ({side})"


def cold_alert(w, limit):
    """Text if the next 24 hours reach the limit (config.json: cold_alert_at), else None."""
    t, _, c = min(w["hours"], key=lambda h: h[2])
    if c > limit: return None
    extra = ", freezing" if c <= 0 else ", frost possible" if c <= 3 else ""
    return f"Cold: {c}°C around {t:%H}:00{extra}"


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
    return sorted(found, key=lambda m: (m[0], m[2] or ""))[:5]


def tables(cfg, year):
    """[(competition, None or [(rank, team, played, points, is ours)])]; None: not started or not available."""
    out = []
    for name, league in cfg.get("tables", {}).items():
        rows = None
        try:
            d = get("ESPN", f"https://site.api.espn.com/apis/v2/sports/soccer/{league}/standings", dict(season=year))
            for group in d.get("children", []):
                entries = group["standings"]["entries"]
                if not any(str(e["team"]["id"]) == str(cfg["espn_team_id"]) for e in entries): continue
                found = []
                for e in entries:
                    st = {x["name"]: x.get("displayValue") for x in e["stats"]}
                    found.append((int(st["rank"]), e["team"]["displayName"], int(st["gamesPlayed"]), int(st["points"]),
                                  str(e["team"]["id"]) == str(cfg["espn_team_id"])))
                if any(r[2] for r in found): rows = sorted(found)
                if len(d["children"]) > 1: name = f"{name}, {group['name']}"
        except (FetchError, KeyError, ValueError, TypeError) as e:
            print(f"::warning::ESPN table for {name} failed ({e!r})")
        out.append((name, rows))
    return out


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


class Canvas:
    """Drawing on a 758-wide grid at 2x, reduced at the end for smooth edges."""
    W, S, L, R = 758, 2, 44, 714

    def __init__(self, height):
        self.H = height
        self.img = Image.new("L", (self.W * self.S, height * self.S), WHITE)
        self.d = ImageDraw.Draw(self.img)
        self.fonts = next((f for f in FONTS if Path(f[0]).exists()), None)
        if not self.fonts: sys.exit("No font found: install fonts-dejavu-core")

    def font(self, size, b=False): return ImageFont.truetype(self.fonts[b], size * self.S)
    def text(self, x, y, s, size, b=False, fill=BLACK, anchor="ls"):
        self.d.text((x * self.S, y * self.S), s, font=self.font(size, b), fill=fill, anchor=anchor)
    def fit(self, s, size, width, b=False):
        f = self.font(size, b)
        if f.getlength(s) <= width * self.S: return s
        while s and f.getlength(s + "…") > width * self.S: s = s[:-1]
        return s.rstrip() + "…"
    def line(self, x1, y1, x2, y2, width=2, fill=BLACK):
        self.d.line([v * self.S for v in (x1, y1, x2, y2)], fill=fill, width=width * self.S)
    def box(self, x1, y1, x2, y2, **k):
        self.d.rectangle([v * self.S for v in (x1, y1, x2, y2)], **k)
    def icon(self, kind, cx, cy, size):
        self.img.paste(draw_icon(kind, size * self.S), (int((cx - size / 2) * self.S), int((cy - size / 2) * self.S)))
    def band(self, y, lines, inverted=False):
        h = 14 + 36 * len(lines)
        self.d.rounded_rectangle([v * self.S for v in (self.L, y, self.R, y + h)], radius=8 * self.S,
                                 fill=BLACK if inverted else WHITE, outline=BLACK, width=2 * self.S)
        for i, s in enumerate(lines):
            room, size = self.R - self.L - 32, 27
            while size > 20 and self.font(size, i == 0).getlength(s) > room * self.S: size -= 1
            self.text(self.L + 16, y + 35 + i * 36, self.fit(s, size, room, i == 0), size, i == 0,
                      fill=WHITE if inverted else BLACK)
        return y + h + 8
    def header(self, title, now):
        self.text(self.L, 64, title, 32, True)
        self.text(self.R, 64, f"Updated {now:%H:%M}", 22, fill=DARK, anchor="rs")
        self.line(self.L, 84, self.R, 84, 3)
    def output(self, width):
        return self.img.resize((width, round(width * self.H / self.W)), Image.LANCZOS)


def three_days(c, w, y):
    d, S, L, R, text, line, icon = c.d, c.S, c.L, c.R, c.text, c.line, c.icon
    col = (R - L) / 3
    for i, (day, code, high, low, rain) in enumerate(w["days"][:3]):
        x = L + i * col + (10 if i else 0)
        if i: line(x - 12, y + 14, x - 12, y + 126, 2, LIGHT)
        text(x, y + 38, "Today" if i == 0 else f"{day:%A}", 26, True)
        icon(describe(code)[1], x + 32, y + 90, 72)
        text(x + 74, y + 82, f"{high}° / {low}°", 27)
        text(x + 74, y + 116, f"Rain {rain}%", 24, fill=DARK)
    return y + 138


def render_top(cfg, w):
    """Home, above the buttons: the weather in brief."""
    c = Canvas(450)
    now, (label, kind) = w["now"], describe(w["code"])
    c.header(f"{now:%A}, {now.day} {now:%B}", now)
    c.text(c.L - 4, 178, f"{w['temp']}°C", 88, True)
    c.text(c.L + 300, 140, c.fit(label, 28, 230), 28, True)
    c.text(c.L + 300, 176, f"Feels like {w['feels']}°C", 26)
    c.icon(kind, c.R - 60, 146, 116)
    y = c.band(202, [x for x in briefing(w) if x])
    three_days(c, w, y)
    return c.output(cfg["width"])


def render_bottom(cfg, w, matches, dollar, news):
    """Home, below the buttons: alerts first, then dollar, next match and headlines while there is room."""
    c = Canvas(290)
    now, y = w["now"], 10
    for alert in (cold_alert(w, cfg.get("cold_alert_at", 5)), match_alert(cfg["team"], matches, now)):
        if alert: y = c.band(y, [alert], inverted=True)
    rows = [("Dollar", f"R$ {money(dollar[0], 2)}  ({percent(dollar[1])})" if dollar else "not available")]
    if matches:
        first, last, time, side, rival = matches[0]
        rows.append((cfg["team"], f"{match_day(first, last, now)}{', ' + time if time else ''}: {rival} ({side})"))
    rows += [(name, title) for name, title in news]
    for name, value in rows:
        if y + 46 > c.H: break
        c.text(c.L, y + 34, c.fit(name, 25, 150, True), 25, True)
        c.text(c.L + 160, y + 34, c.fit(value, 25, c.R - c.L - 160), 25)
        y += 46
        c.line(c.L, y, c.R, y, 1, LIGHT)
    return c.output(cfg["width"])


def money(v, digits=2):
    """1234.5 -> 1.234,50, as written in Brazil"""
    return f"{v:,.{digits}f}".translate(str.maketrans(",.", ".,"))


def percent(v):
    return f"{v:+.2f}%".replace(".", ",")


def render_weather(cfg, w):
    c = Canvas(790)
    d, S, L, R, text, line, icon = c.d, c.S, c.L, c.R, c.text, c.line, c.icon
    label, kind = describe(w["code"])
    text(L - 6, 122, f"{w['temp']}°C", 120, True)
    text(L, 170, f"{label}, feels like {w['feels']}°C", 28)
    text(L, 210, f"Wind {w['wind']} km/h {w['wind_dir']}   Humidity {w['humidity']}%", 28)
    icon(kind, R - 84, 92, 168)
    y = c.band(230, [x for x in briefing(w) if x])

    y = three_days(c, w, y)
    line(L, y, R, y, 2, MID)

    # Rain probability: the chart fills the space that is left
    hours = w["hours"][:HOURS]
    text(L, y + 40, "Rain % and temperature", 28, True)
    peak = max(hours, key=lambda h: h[1])
    text(R, y + 40, f"Peak {peak[0]:%H}:00" if peak[1] >= 20 else "Rain unlikely", 26, anchor="rs")
    top, base = y + 78, 708
    slot = (R - L) / len(hours)
    for i, (t, p, temp) in enumerate(hours):
        x = L + i * slot
        h = (base - top) * p / 100
        if h >= 1:
            d.rectangle([(x + 5) * S, (base - h) * S, (x + slot - 5) * S, base * S], fill=BLACK if p >= 50 else MID)
        text(x + slot / 2, base - h - 7, f"{p}", 22, p >= 50, anchor="ms")
        text(x + slot / 2, base + 28, f"{t:%H}h", 23, fill=DARK, anchor="ms")
        text(x + slot / 2, base + 62, f"{temp}°", 25, True, anchor="ms")
    line(L, base, R, base, 2)

    return c.output(cfg["width"])


def ordinal(n):
    return f"{n}{'th' if n % 100 in (11, 12, 13) else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def render_team(cfg, now, matches, standings):
    c = Canvas(790)
    c.text(c.L, 46, "Next matches", 28, True)
    for i, (first, last, time, side, rival) in enumerate(matches[:4]):
        y = 88 + i * 72
        c.text(c.L, y, side.capitalize(), 28)
        c.text(c.L + 104, y, c.fit(rival, 28, c.R - c.L - 104, True), 28, True)
        c.text(c.L + 104, y + 32, f"{match_day(first, last, now)}, {time or 'time to confirm'}", 25)
    if not matches: c.text(c.L, 88, "No matches scheduled", 28)
    y = 88 + 72 * max(1, len(matches[:4])) - 14
    for name, rows in standings:
        c.line(c.L, y, c.R, y, 2, MID)
        c.text(c.L, y + 40, c.fit(name, 28, 430, True), 28, True)
        if not rows:
            c.text(c.L, y + 76, "Table not available yet", 26, fill=DARK)
            y += 98
            continue
        at = next(i for i, r in enumerate(rows) if r[4])
        c.text(c.R, y + 40, f"{ordinal(rows[at][0])}, {rows[at][3]} pts", 28, True, anchor="rs")
        # Our team with its neighbours
        start = max(0, min(at - 1, len(rows) - 3))
        for i, (rank, team, played, points, ours) in enumerate(rows[start:start + 3]):
            ry = y + 76 + i * 34
            c.text(c.L + 36, ry, str(rank), 25, ours, anchor="rs")
            c.text(c.L + 52, ry, c.fit(team, 25, 380, ours), 25, ours)
            c.text(c.R - 110, ry, f"{played} pld", 25, ours, anchor="rs")
            c.text(c.R, ry, f"{points} pts", 25, ours, anchor="rs")
        y += 166
    return c.output(cfg["width"])
