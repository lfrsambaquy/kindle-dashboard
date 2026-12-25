#!/usr/bin/env python3
"""Build the web pages into site/.

  python3 build.py            live data
  python3 build.py --sample   made-up weather, fixtures from matches.txt, no news or markets, no network
"""
import html, json, shutil, sys, time
import feeds, render as r

IDLE = 300   # seconds before the other screens go back to Home
esc = html.escape


def write(name, title, updated, body):
    """Home reloads itself; every other page has a Back button and returns to Home when left alone."""
    home = name == "index"
    bar = "" if home else (f'<div id="bar"><a href="index.html">&lsaquo; Back</a><b>{esc(title)}</b>'
                           f'<span>Updated {updated}</span></div>')
    out = (r.HERE / "page.html").read_text()
    for k, v in (("{{REFRESH}}", "1800" if home else f"{IDLE};url=index.html"), ("{{CLASS}}", "home" if home else "sub"),
                 ("{{BODY}}", bar + body)):
        out = out.replace(k, v)
    (r.HERE / "site" / f"{name}.html").write_text(out)


def news_page(sections):
    tabs = "".join(f'<a class="{'' if i else 'on'}">{esc(n)}</a>' for i, (n, _) in enumerate(sections))
    lists = ""
    for i, (name, items) in enumerate(sections):
        rows = "".join(f'<li>{esc(t)}<div>{esc(s)}</div></li>' for t, s in items) or "<p>No headlines right now</p>"
        lists += f'<ul class="{'' if i else 'on'}">{rows}</ul>'
    return f'<div id="tabs">{tabs}</div><div id="news">{lists}</div><p class="hint">Tap a headline for more</p>'


def markets_page(m):
    def table(title, day, rows):
        when = f"<span>{day.day} {day:%b}</span>" if day else ""
        lines = "".join(f"<tr><td><b>{esc(code)}</b><td>{esc(name)}<td class=n>{price}<td class=n><b>{r.percent(ch)}</b></tr>"
                        for code, name, price, ch in rows) or "<tr><td>Not available right now</tr>"
        return f"<h2>{title}{when}</h2><table>{lines}</table>"
    big = lambda label, v, text: f'<div class="big">{label}<b>{text}</b>{r.percent(v[1])} on the day</div>' if v else ""
    return ("<div id=bigs>" + big("Dollar", m["dollar"], "R$ " + r.money(m["dollar"][0]) if m["dollar"] else "")
            + big("Ibovespa", m["index"], r.money(m["index"][0], 0) if m["index"] else "") + "</div>"
            + table("Ibovespa: top 3 gains", m["ibov_day"], [(c, "", "R$ " + r.money(p), ch) for c, p, ch in m["ibov"]])
            + table("NYSE: top 3 gains", m["nyse_day"], [(c, n, "US$ " + r.money(p), ch) for c, n, p, ch in m["nyse"]])
            + '<p class="hint">Prices can be an hour or more old. NYSE: larger companies only.</p>')


def main():
    live = "--sample" not in sys.argv
    cfg = json.loads((r.HERE / "config.json").read_text())
    try:
        weather = r.fetch(cfg) if live else r.sample()
    except r.FetchError as e:
        sys.exit(str(e))
    now = weather["now"]
    matches = r.next_matches(cfg, now, live)
    standings = r.tables(cfg, matches[0][0].year if matches else now.year) if live else [(n, None) for n in cfg["tables"]]
    news = [(s["name"], feeds.headlines(s) if live else []) for s in cfg["news"]]
    money = feeds.markets(cfg) if live else dict(dollar=None, index=None, ibov=[], ibov_day=None, nyse=[], nyse_day=None)
    items = feeds.shopping(r.HERE / "shopping.txt")
    print("News:", {n: len(i) for n, i in news}, "Markets:", len(money["ibov"]), len(money["nyse"]), bool(money["dollar"]))

    site = r.HERE / "site"
    shutil.rmtree(site, ignore_errors=True)
    site.mkdir()
    # A new ?v= on every build stops the Kindle browser from showing a cached image.
    stamp = int(time.time())

    def image(name, picture, alt, css=""):
        picture.save(site / f"{name}.png", optimize=True)
        return f'<img class="{css}" src="{name}.png?v={stamp}" alt="{alt}">'

    buttons = "".join(f'<a href="{p}.html">{esc(t)}</a>' for p, t in (
        ("weather", "Weather"), ("news", "News"), ("markets", "Markets"), ("team", cfg["team"]), ("shopping", "Shopping")))
    updated = f"{now:%H:%M}"
    write("index", "Home", updated,
          image("top", r.render_top(cfg, weather), "Weather in brief", "top") + f'<div id="nav">{buttons}</div>'
          + image("bottom", r.render_bottom(cfg, weather, matches, money["dollar"], [(n, i[0][0]) for n, i in news if i]),
                  "Alerts, dollar, next match and headlines", "bottom"))
    write("weather", cfg["city"], updated, image("weather", r.render_weather(cfg, weather), "Weather", "full"))
    write("news", "News", updated, news_page(news))
    write("markets", "Markets", updated, markets_page(money))
    write("team", cfg["team"], updated, image("team", r.render_team(cfg, now, matches, standings), "Matches and tables", "full"))
    rows = "".join(f"<li><span></span>{esc(i)}</li>" for i in items)
    write("shopping", "Shopping list", updated, f'<ul id="list">{rows}</ul>' if rows else "<p>Nothing to buy</p>")


if __name__ == "__main__":
    main()
