#!/usr/bin/env python3
"""Save the list sent by the iPhone Shortcut (environment variable SHOPPING) to shopping.txt.

One item per line. The word LIST in front is optional, but only with it can an empty list clear the page:
without it, an empty text is a normal run that leaves the list alone.
"""
import os
from pathlib import Path


def parse(text):
    """None when nothing was sent, else the cleaned items."""
    text = text.strip()
    if not text: return None
    if text.split()[0] == "LIST": text = text[4:]
    items = []
    for line in text.splitlines():
        item = " ".join("".join(c if c.isprintable() else " " for c in line).split())[:60]
        if item and item not in items: items.append(item)
    return items[:100]


if __name__ == "__main__":
    items = parse(os.environ.get("SHOPPING", ""))
    if items is None:
        print("No list received: shopping.txt stays as it is")
    else:
        (Path(__file__).resolve().parent / "shopping.txt").write_text("".join(i + "\n" for i in items))
        print(f"Saved {len(items)} items")
