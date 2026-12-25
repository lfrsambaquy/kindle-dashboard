"""News, markets and shopping list. Every function returns None or an empty list when its source fails."""
import csv, html, io, json, os, re, urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime
from zoneinfo import ZoneInfo

YAHOO = "https://query1.finance.yahoo.com/"


def download(name, url):
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.read()
    except OSError as e:
        # The address is not printed: the shopping list's is private.
        print(f"::warning::{name} failed: {getattr(e, 'code', '') or type(e).__name__}")


def plain(s):
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", html.unescape(s or ""))).split())


def headlines(source, limit=5):
    """[(title, summary or publisher)] for one entry of "news" in config.json."""
    raw = download(source["name"], source["url"])
    if not raw: return []
    try:
        items = ET.fromstring(raw).iter("item")
    except ET.ParseError:
        print(f"::warning::{source['name']}: not a news feed")
        return []
    out, seen = [], []
    for it in items:
        title, note = plain(it.findtext("title")), plain(it.findtext("description"))
        publisher = plain(it.findtext("source"))
        if publisher:   # Google News: "Headline - Publisher", and no summary
            title = title.removesuffix(" - " + publisher)
            note = "Source: " + publisher
        if not title or re.search(source.get("skip") or r"(?!)", title, re.I): continue
        # Skip the same story told by another site
        words = set(re.findall(r"\w{5,}", title.lower()))
        if any(len(words & s) >= 0.5 * min(len(words), len(s)) for s in seen if words and s): continue
        seen.append(words)
        out.append((title, note[:320]))
        if len(out) == limit: break
    return out


def yahoo(name, path):
    raw = download(name, YAHOO + path)
    try:
        return json.loads(raw) if raw else {}
    except ValueError:
        print(f"::warning::{name}: unreadable answer")
        return {}


def prices(symbols):
    """{symbol: (price, change in %, time of the trading day)}"""
    out = {}
    for i in range(0, len(symbols), 20):
        part = ",".join(urllib.request.quote(s) for s in symbols[i:i + 20])
        for s, v in yahoo("Yahoo prices", f"v8/finance/spark?symbols={part}&range=1d&interval=1d").items():
            if isinstance(v, dict) and v.get("fulldayPrice") and v.get("fulldayChangePercent") is not None and v.get("timestamp"):
                out[s] = (v["fulldayPrice"], v["fulldayChangePercent"], v["timestamp"][-1])
    return out


def markets(cfg):
    day = lambda t, tz: datetime.fromtimestamp(t, ZoneInfo(tz))
    main = prices(["BRL=X", "^BVSP"])
    shares = prices([s + ".SA" for s in cfg["ibovespa"]])
    # A share that did not trade in the latest session keeps an old change: leave it out.
    last = max((day(v[2], cfg["timezone"]).date() for v in shares.values()), default=None)
    ibov = sorted(((s.removesuffix(".SA"), p, c) for s, (p, c, t) in shares.items()
                   if day(t, cfg["timezone"]).date() == last), key=lambda x: -x[2])[:3]
    found = yahoo("Yahoo NYSE", "v1/finance/screener/predefined/saved?scrIds=day_gainers&count=250")
    try:
        quotes = [q for q in found["finance"]["result"][0]["quotes"] if q.get("exchange") == "NYQ"]
        quotes.sort(key=lambda q: -q["regularMarketChangePercent"])
        nyse = [(q["symbol"], plain(q.get("shortName") or ""), q["regularMarketPrice"], q["regularMarketChangePercent"])
                for q in quotes[:3]]
        nyse_day = day(quotes[0]["regularMarketTime"], "America/New_York").date() if quotes else None
    except (KeyError, IndexError, TypeError):
        nyse, nyse_day = [], None
    return dict(dollar=main.get("BRL=X"), index=main.get("^BVSP"),
                ibov=[x for x in ibov if x[2] > 0], ibov_day=last, nyse=nyse, nyse_day=nyse_day)


def shopping(fallback):
    """Column A of the Google Sheet published as CSV (secret SHOPPING_SHEET_URL), else shopping.txt."""
    url = os.environ.get("SHOPPING_SHEET_URL", "").strip()
    raw = download("Shopping sheet", url) if url.startswith("https://docs.google.com/") else None
    if raw is not None:
        text = raw.decode("utf-8", "replace")
        if not text.lstrip().startswith("<"):
            rows = [r[0].strip() for r in csv.reader(io.StringIO(text)) if r and r[0].strip()]
            print(f"{len(rows)} rows from the shopping sheet")
            return [r for i, r in enumerate(rows) if i or r.lower() not in ("shopping list", "shopping", "item", "items", "lista", "compras")]
        print("::warning::Shopping sheet: got a web page, not CSV. Publish it to the web as CSV.")
    return [s.strip() for s in fallback.read_text().splitlines() if s.strip()]
