# Nova Scotia outage tracker

Build a fast, independent GitHub Pages site that shows current power outages, recent history and local weather forecasts in Nova Scotia. A visitor should be able to select a service area, see how many customers are affected, inspect the past week and check the next 72 hours of weather.

## UI design references

Before starting UI work, inspect `project-files/design-mockup/` recursively. The owner will add mockups there. Use the latest relevant mockups for layout, typography, spacing, map controls, responsive behavior and interaction states. Read any accompanying notes. Preserve the originals. Compare desktop and mobile screenshots with the supplied designs. Keep keyboard navigation, the accessible list, real data semantics and clear freshness labels. If there are no mockups yet, proceed with the architecture and synthetic fixtures. Do not infer visual choices from the research tables.

## Start here

1. Read [Architecture](project-files/docs/architecture.md) for the system boundaries and browser budget.
2. Read [Data contracts](project-files/docs/data.md) before writing a parser or changing units, timestamps or file formats.
3. Follow [Implementation and acceptance tests](project-files/docs/implementation.md) in order. For a new checkout, start at M1. For an existing project, run its tests and start at the first unmet acceptance check.
4. Use [Operations](project-files/docs/operations.md) for automation, permissions, recovery and deployment. Check [source notes](project-files/docs/sources.md) for evidence and data rights.
5. Before implementing any risk calculation, read the [backtest results](project-files/docs/forecast-study.md) and [exact formula](project-files/docs/forecast-method.md). The 18 counties in that study differ from the utility’s service areas. Reuse the fitted parameters in `project-files/research/` and verify the example scores. Keep research files out of the Pages artifact.
6. For the 100-customer outcome, read the [follow-up comparison](project-files/docs/forecast-100.md). Use its own coefficients. Keep the 500-customer model intact for the original outcome.
7. For a finer spatial forecast, use the [grid study](project-files/docs/forecast-grid.md). Compare the frozen local history model with its own baseline. Keep grid, county and service-area data distinct. See [working files](project-files/README.md) for the dataset index.

If asked to implement the whole project, continue through M4. M5 describes optional follow-up work. These files specify a target design. Inspect the checkout before assuming any code or command exists. Keep `AGENTS.md` at the repository root. Current guides are in `project-files/docs/`.

## Decisions to preserve

- Use one GitHub repository, GitHub Actions and GitHub Pages. Visitors need no account. The project requires no other hosting provider, map key, paid service or long-running process.
- Use a small Python 3.12 command-line program with the standard library, plus static HTML, CSS, JavaScript modules and a local SVG map. Keep the first implementation free of compilation and package installation on the ten-minute path. Introduce dependencies only for a demonstrated need.
- Use the provincial summary and service-area report. The initial map places labelled points near communities. It does not show individual customers or service boundaries.
- Record validated readings in daily text files on the `data` branch. Rebuild SQLite locally for analysis. Generate small public JSON views for Pages. A fresh runner must be able to rebuild the site without a cache, previous deployment or database.
- Use one scheduled writer. Keep site publication independent of collection success. A failed publication must be recoverable from Git without contacting upstream services.
- Treat every pushed branch and release in a public repository as public. Confirm that collected fields may be published before sending real data to GitHub. Until then, use synthetic fixtures for the public demo and test live reads locally. Never publish raw account data or secrets.

## Correctness

- Display official provincial totals. Never sum masked counts, infer hidden values or convert missing values to zero. Keep a source timestamp next to each independently refreshed layer.
- Fetch both outage files from one directory. A partial pair cannot supersede a valid pair. Old data stays visible with its age. History has explicit breaks where readings are missing.
- Store UTC timestamps and display Atlantic time with daylight saving. Save forecast retrieval time separately from weather validity time. Never silently replace a previous forecast with a later one for historical analysis.
- Forecast means weather in the first release. Outage probabilities require independent evaluation on held-out storms. Never present a weather warning or heuristic as an outage probability.
- Validate remote input before writing files. Use fixed HTTPS origins, safe path components, finite timeouts and capped response sizes. Treat upstream strings as text in the browser. Never execute content from the data branch.
- Make every view usable with a keyboard and without the map. Provide visible focus, textual status and meaningful units. Respect reduced motion.

## Working agreement

Read the affected flow, reuse existing code and prefer the simplest change that passes its tests. Keep scheduling, thresholds and units explicit. Use deterministic fixtures, an injectable clock and a temporary directory for tests. Keep network tests opt-in. Explain unusual constraints in comments. Preserve unrelated edits.

Write concise engineering prose. Lead with the outcome and show evidence. Avoid em dashes, vague pronouns and ticket IDs in source and committed documentation. Use neutral branch identifiers and omit AI attribution in commits. Do not deploy, change repository settings or push unless authorized.

For each completed change, report the files changed, tests run, measurements and remaining gaps. Distinguish verified behavior from proposed targets. For a release, offer a changelog update, commit, tag, push and optional GitHub release.
