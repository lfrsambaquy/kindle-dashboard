#!/usr/bin/env python3
"""Save the list sent by the iPhone Shortcut (environment variable SHOPPING) to shopping.txt.

The text must start with a line saying LIST, so that an empty list can be told apart from a normal run.
"""
import os
from pathlib import Path


def parse(text):
    """None when this is not a list, else the cleaned items."""
    lines = text.lstrip().splitlines()
    if not lines or lines[0].strip() != "LIST": return None
    items = []
    for line in lines[1:]:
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
