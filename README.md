# Power Out NS

[Live Nova Scotia outages and seven-day outlook](https://gruberb.github.io/power-out-ns/)

Choose a service area to see reported customers affected, current modelled weather, daily outage risk, wind and snow, hourly forecasts and up to seven days of readings. Halifax opens by default. A saved home area stays in the browser.

## Run locally

Use Python 3.12 from the repository root. Choose a fresh output directory for each build.

```sh
python3 -m unittest discover -s tests
python3 -m tracker collect --journal work/live
python3 -m tracker.predict work/live/county
python3 -m tracker build --journal work/live --out work/site
python3 -m http.server 8000 --bind 127.0.0.1 --directory work/site
python3 -m tracker import --journal work/live --database work/analysis.sqlite
```

## Publication

The Publish workflow requests a run every ten minutes. GitHub can delay or skip runs. The collector checks the outage report each run, current weather hourly and forecast series every six hours. Failed reads preserve previous values. Check each layer’s timestamp.

The signed tag `readings-2026-12-25` preserves the starting snapshot. Actions restores the newest `live-journal` artifact by creation time, collects updates, exports the site and saves a rolling journal with nine preceding UTC days and the last valid readings. Artifacts expire after two days. For recovery, dispatch Publish with republish to skip provider requests. Archive the latest `live-journal` artifact before pausing updates for more than two days. A missing artifact falls back to the signed starting snapshot. The workflow never signs commits or receives personal keys.

## Sources

- [Nova Scotia Power outage map](https://outagemap.nspower.ca/external/default.html) for provincial totals and service-area reports. This is an independent project. Service areas do not establish individual household status.
- [Open-Meteo](https://open-meteo.com/) weather under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Gusts are rounded to km/h for display.
- [Municipal boundaries](https://data.novascotia.ca/Municipalities/Municipality-Boundaries/7bqh-hssn), simplified locally. Contains information licensed under the [Open Government Licence – Nova Scotia](https://novascotia.ca/opendata/licence.asp). Community locations are approximate.

## Seven-day county outlook

The headline estimates the chance of at least one new unplanned report affecting 100 or more customers in a county during six hours. A reference community selects its geographic county. Utility service areas can cross county lines. A daily peak applies only to the displayed period. The score cannot establish household risk, outage duration or restoration time.

Every six hours, `python3 -m tracker.predict work/live/county` requests current [NOAA GFS Global forecasts via Open-Meteo](https://open-meteo.com/en/docs/gfs-api) at 18 county reference points. Each capture stores the grid, retrieval time, inputs and 28 scores per county. Each window starts at 00, 06, 12 or 18 UTC. The six hourly samples ending one through six hours later provide peak gust, mean temperature, precipitation and circular mean wind components for the frozen direction model. The accompanying snowfall total uses those same hours. Missing model inputs suppress the affected window. Missing snowfall leaves the probability intact.

The browser groups upcoming windows by start date in Atlantic time and displays the first seven dates. The earliest window wins a tie. The study used forecasts with roughly 24 hours of lead time. Calibration across all seven days has not been established. The December 2026 study inputs are test fixtures only.
