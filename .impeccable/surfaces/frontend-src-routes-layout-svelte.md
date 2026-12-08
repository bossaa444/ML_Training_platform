---
version: 1
slug: "frontend-src-routes-layout-svelte"
primary_target: "frontend/src/routes/+layout.svelte"
related_targets: []
---

## Scope
Operate surface: the app shell of ML Training Platform (rail, top bar, five empty routes) and the design system it carries. Audience: an in-house dev team and a factory data team, about five people at office desks, Thai, English or Chinese. Real data screens follow in later tasks.

## Direction contract

THESIS: Every dataset version, run and job is identified like a wire in a harness: a permanent short number, its plain name, and a three-band colour tag that never changes between screens and doubles as that run's chart colour. It refuses the dark notebook shell with one accent colour.

OWN-WORLD: Cool enamel-grey ground, deep ink-blue rail, ten muted insulation colours for identity bands and chart series, signal red, amber and green only for state and always with icon and text, one violet reserved for the current selection. Noto Sans in Latin, Thai and Simplified Chinese, tabular numerals, dense rows, hairline rules.

STORY: A team member opens the app, sees which datasets exist, what is running and who owns it, and reaches explore, train or compare in one click without losing track of which run is which.

FIRST VIEWPORT: 1440x900. Left rail 232px (Datasets, Experiments, Connectors, Jobs, System). Top bar with running-jobs counter, language, theme. Main area: dataset table on the left (about 65%) with band, DS number, name, rows, size, uploader; "Running now" panel on the right (about 35%) with job rows and progress. Primary action is Upload CSV, top right of the dataset area.

FORM: assigned, position 5 of 7 grounded candidates (cable and pipe colour coding), seed:40c36f8d024d92eb.

FINISH: unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance

## Open decisions
- System name and logo: use the plain name "ML Training Platform" as text; invent no logo.
- Mobile is out of scope for v1; the shell must still hold at 1024px.
