# Power Out NS

[Live Nova Scotia outages and wind forecasts](https://gruberb.github.io/power-out-ns/)

Choose a service area to see reported customers affected, current modelled weather, peak gusts for seven Atlantic days, hourly forecasts and up to seven days of readings. Halifax opens by default. A saved home area stays in the browser.

## Run locally

Use Python 3.12 from the repository root. Choose a fresh output directory for each build.

```sh
python3 -m unittest discover -s tests
python3 -m tracker collect --journal work/live
python3 -m tracker build --journal work/live --out work/site
python3 -m http.server 8000 --bind 127.0.0.1 --directory work/site
python3 -m tracker import --journal work/live --database work/analysis.sqlite
```

## Publication

The Publish workflow requests a run every ten minutes. GitHub can delay or skip runs. The collector checks the outage report each run, current weather hourly and forecast series every six hours. Failed reads preserve previous values. Check each layer’s timestamp.

The signed data branch supplies the starting snapshot. Actions restores the latest readings artifact, collects updates, exports the site and saves a rolling journal with nine preceding UTC days and the last valid readings. Artifacts expire after two days. For recovery, dispatch Publish with republish to skip provider requests. Archive the latest readings artifact before pausing updates for more than two days. A missing artifact falls back to the signed starting snapshot. The workflow never signs commits or receives personal keys.

## Sources

- [Nova Scotia Power outage map](https://outagemap.nspower.ca/external/default.html) for provincial totals and service-area reports. This is an independent project. Service areas do not establish individual household status.
- [Open-Meteo](https://open-meteo.com/) weather under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Hourly gust forecasts are rounded to km/h and grouped by Atlantic day.
- [Municipal boundaries](https://data.novascotia.ca/Municipalities/Municipality-Boundaries/7bqh-hssn), simplified locally. Contains information licensed under the [Open Government Licence – Nova Scotia](https://novascotia.ca/opendata/licence.asp). Community locations are approximate.

## Experimental county outlook

The headline estimates the chance of at least one new unplanned outage report affecting 100 or more customers in a county during six hours. A reference community selects its geographic county. Utility service areas can cross county lines. The probability cannot establish household risk, outage duration or restoration time.

Every six hours, `python3 -m tracker.predict work/live/county` requests the six GFS Global previous-day forecast hours ending one through six hours after the target start. The target begins 12 hours after the scheduled UTC decision. Captures include the actual retrieval time, grid, hourly inputs and frozen direction-model score. A missing hour suppresses that estimate. The December 26, 2026 06:00 UTC window uses the study’s saved GFS aggregates and expires at noon UTC. The direction model remains experimental. In the held-out 2026 comparison, only 239 of 1,561 periods above the 10% cutoff had qualifying reports.

The seven-day strip shows local peak gusts. The weather card uses local Open-Meteo gusts and snowfall for the selected six-hour period. The model uses separate [NOAA GFS forecasts from Open-Meteo Previous Runs](https://open-meteo.com/en/docs/previous-runs-api).
