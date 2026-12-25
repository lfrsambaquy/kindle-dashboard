#!/usr/bin/env python3
"""Build the web pages into site/.

  python3 build.py            live data
  python3 build.py --sample   made-up weather and fixtures from matches.txt, no network
"""
import html, json, shutil, sys, time
import render as r

PAGES = [("index", "Home"), ("team", None), ("shopping", "Shopping")]
IDLE = 300   # seconds before the other screens go back to Home


def page(cfg, name, body):
    nav = "".join(f'<a href="{p}.html"{" class=on" if p == name else ""}>{html.escape(label or cfg["team"])}</a>'
                  for p, label in PAGES)
    refresh = "1800" if name == "index" else f"{IDLE};url=index.html"
    out = (r.HERE / "page.html").read_text()
    for k, v in (("{{REFRESH}}", refresh), ("{{NAV}}", nav), ("{{BODY}}", body)):
        out = out.replace(k, v)
    (r.HERE / "site" / f"{name}.html").write_text(out)


def main():
    live = "--sample" not in sys.argv
    cfg = json.loads((r.HERE / "config.json").read_text())
    try:
        weather = r.fetch(cfg) if live else r.sample()
    except r.FetchError as e:
        sys.exit(str(e))
    now = weather["now"]
    matches = r.next_matches(cfg, now, live)
    year = matches[0][0].year if matches else now.year
    standings = r.tables(cfg, year) if live else [(n, None) for n in cfg["tables"]]

    site = r.HERE / "site"
    shutil.rmtree(site, ignore_errors=True)
    site.mkdir()
    r.render_home(cfg, weather, matches).save(site / "home.png", optimize=True)
    r.render_team(cfg, now, matches, standings).save(site / "team.png", optimize=True)

    # A new ?v= on every build stops the Kindle browser from showing a cached image.
    img = '<img src="%s.png?v=' + str(int(time.time())) + '" alt="%s">'
    page(cfg, "index", img % ("home", "Weather and alerts"))
    page(cfg, "team", img % ("team", "Next matches and table"))
    items = [s.strip() for s in (r.HERE / "shopping.txt").read_text().splitlines() if s.strip()]
    rows = "".join(f"<li><span></span>{html.escape(i)}</li>" for i in items) or "<p>Nothing to buy</p>"
    page(cfg, "shopping", f'<h1>Shopping list</h1><ul id="list">{rows}</ul>')


main()
