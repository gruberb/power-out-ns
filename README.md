# Power Out NS

[Open the demo](https://gruberb.github.io/power-out-ns/) or [check the official outage map](https://outagemap.nspower.ca/external/default.html).

The demo replays a synthetic week ending January 15, 2026 at 14:00 Atlantic time. Search 33 service areas, save a home area in your browser, compare local and provincial readings and inspect 72 hours of simulated weather. Masked values hide exact counts. Missing readings leave breaks in history.

## Run locally

Use Python 3.12 from the repository root. Choose a fresh output directory for each build.

```sh
python3 -m unittest discover -s tests
python3 -m tracker demo --journal work/demo
python3 -m tracker build --journal work/demo --synthetic --out work/site
python3 -m http.server 8000 --bind 127.0.0.1 --directory work/site
python3 -m tracker import --journal work/demo --database work/analysis.sqlite
```

For a private provider check, run `python3 -m tracker collect --journal work/private` and build from that directory without `--synthetic`. Repeat collection to retry missing components. A failed source produces a nonzero exit even if other readings succeeded. Keep live journals off public branches pending redistribution review.

## Publication

GitHub Actions tests changes, builds from the separate signed synthetic `data` branch and deploys the static artifact on pushes to `main`. Run Publish manually to recover a deployment without provider access. The workflow has no repository write access. Live scheduling requires rights review and a signing arrangement for automated data commits. Never upload a personal signing key to Actions.

The map uses a simplified [Natural Earth](https://www.naturalearthdata.com/) 1:10m provincial outline (public domain). Community locations are approximate. The local adapters read Nova Scotia Power reports and [Open-Meteo](https://open-meteo.com/) modelled weather. County studies and design originals stay local. Experimental scores never appear in the site.
