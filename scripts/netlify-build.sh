#!/usr/bin/env bash
# Assemble the static explorer site for Netlify in ./site:
#   index.html, catalogue.json, atlas.js/.css, views.js, ride.js, tempo.js, folk.js and the map shapes (geo/) from src/maestro/explorer, credits.html from web (maestro-images site),
#   canon/ (index.json and snapshots written by `maestro-explore --out`) from web/canon, if present.
# Without snapshots the page still opens on the maestro picker (every maestro shown as not ready).
set -euo pipefail
cd "$(dirname "$0")/.."
rm -rf site
mkdir -p site
cp src/maestro/explorer/index.html src/maestro/explorer/catalogue.json src/maestro/explorer/atlas.js src/maestro/explorer/atlas.css src/maestro/explorer/views.js src/maestro/explorer/ride.js src/maestro/explorer/tempo.js src/maestro/explorer/folk.js site/
cp -r src/maestro/explorer/geo site/geo
# The world network page (maestro-world build writes its data to web/canon/world)
if [ -f web/canon/world/map.json ]; then cp src/maestro/explorer/world.html site/; fi
# Image credits page (maestro-images site), beside the page
if [ -f web/credits.html ]; then cp web/credits.html site/; fi
if [ -f web/canon/index.json ]; then
  cp -r web/canon site/canon
  echo "netlify-build: copied $(find site/canon -name '*.json' | wc -l) canon files"
else
  echo "netlify-build: no web/canon/index.json; publishing the picker without canon snapshots"
fi
