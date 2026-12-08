# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Stack

SvelteKit 3 (Svelte 5, TypeScript) built as a static single-page app and served by FastAPI. Decided in the project spec (`.kiro/specs/ml-platform-web/`), not delegated.

## Users

An in-house software development team and the data team of a factory. About 4-5 people share one instance on an ordinary on-premises or company server. Everyone has the same permissions; there are no roles. They work with the factory's own data, which is large and comes from CSV files first, then databases, REST APIs and raw files on the server.

Interface languages are Thai, English and Chinese. Which language each person uses is not recorded; the UI must treat all three as first-class.

## Product Purpose

A self-hosted web tool for data science and ML training on large datasets. A user brings in data, explores and cleans it, trains and compares models, then applies the best model to new data. v1 covers tabular data (classification and regression). Text, image, audio, signal and YOLO modules follow in later releases.

Success: a team member can take a multi-gigabyte CSV to a trained, compared and usable model without the tool running out of memory, freezing, or losing work when a tab is closed.

## Positioning

An alternative for teams that cannot use off-the-shelf ML software. The reason those teams cannot use it (cost, licensing, data policy, network isolation) was not stated and is undecided here. What is confirmed: it runs on the team's own server, handles large data, and the team can modify it because they build it.

## Operating Context

- One shared server, no cloud dependency assumed. GPU may or may not exist; the tool must work on CPU and use a GPU when detected.
- Long-running work (ingest, profiling, training, batch prediction) runs in the background. Users close the tab and return later.
- Data sources in order of arrival: CSV upload, then database connections, REST APIs, and files already on the server.
- Credentials for databases and APIs are stored by the tool, so access to the app must be controlled by a simple login (all accounts equal).
- Data may be confidential factory data. Models and datasets never leave the server.

## Capabilities and Constraints

- v1 scope: datasets (upload, versions, explorer, profile, recipes), jobs queue, training, experiments and comparison, model download and prediction, connectors, system status, simple login.
- Tabular only in v1. Do not design screens for text, image, audio, signal or YOLO yet.
- No roles or per-project permissions.
- Large data is the core constraint: screens must stay responsive on datasets with millions of rows (paged, virtualized, asynchronous). Never assume data fits on screen or in memory.
- Errors from the backend arrive as codes and are translated in the UI into the user's language.
- Open: which exact database engines the factory uses (PostgreSQL, MySQL, SQL Server and SQLite are planned), and whether a GPU will exist.

## Evidence on Hand

No customer quotes, benchmarks, case studies or brand assets exist. Do not invent any. The legacy Streamlit app in `legacy/streamlit/` shows the previous interface and its Thai, English and Chinese strings.

## Product Principles

1. Honest about scale: show progress, sampling and limits plainly instead of hiding them.
2. Work survives the browser: anything long-running is a job the user can leave and come back to.
3. Plain language over ML jargon where a plain word exists, with the technical term available on demand.
4. The same quality in Thai, English and Chinese; no language is a translation afterthought.
5. Every result is traceable: which data version, which settings, which run, who started it.

## Accessibility & Inclusion

Thai, English and Chinese text must render correctly, including line breaking and font coverage for all three scripts. Light and dark themes are planned. Beyond that, no formal accessibility standard was stated; aim for keyboard operability and legible contrast by default.
