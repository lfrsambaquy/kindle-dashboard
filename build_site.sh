#!/bin/sh
# Build the web page into site/. Arguments are passed to render.py (e.g. --sample).
set -e
cd "$(dirname "$0")"
python3 render.py "$@"
mkdir -p site
cp dashboard.png site/
# A new ?v= on every build stops the Kindle browser from showing a cached image.
sed "s/BUILD/$(date +%s)/" page.html > site/index.html
