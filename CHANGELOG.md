# Changelog

## Unreleased

- Added dashboard search preferences, local refiltering and a paginated All Jobs view.
- Separated unverified pay and sponsorship leads from scored roles when enabled.
- Improved experience, title and qualification matching and constrained local model responses to a JSON schema.
- Renamed the dashboard's Saved label to Filtered while retaining existing database values.

## 0.3.0-rc.2

[Issue #1](https://github.com/R13NICK/AI-Job-Search-Agent/issues/1) covers the six screening regressions.

- Prefer full descriptions over duplicate leads and respect numeric zero experience.
- Separate visa offers from unrelated negatives and distinguish explicit base pay from total compensation.
- Route unverified mandatory clauses to unscored review before matching.
- Reconcile observed changes on the local board while preserving application stage and notes.
- Added 11 regression tests. See [upgrade guidance](README.md#screening-decisions-in-rc2) for regional pay settings and review behavior.

### Documentation since RC1

- Added a [development history and regression guide](DEVELOPMENT.md) with the two-run demo results, implementation links and known limitations.
- Corrected the README's description of the two local ports and distinguished optional services from the screening API.

## [0.3.0-rc.1](https://github.com/R13NICK/AI-Job-Search-Agent/releases/tag/v0.3.0-rc.1)

The first public release candidate combines earlier local builds. The milestones below describe development stages, not separate GitHub releases.

### Application tracking

- Added a searchable local dashboard with Saved, Submitted and Closed stages, private notes and CSV export.
- Preserved stage and notes as screening updates job details. Existing local databases gain an applications table on first use. Run a fresh scan to populate it. Browser history and old CSVs are not automatically imported.
- Added optional minimum experience filtering for structured tracker rows. Unknown experience remains eligible.

### Earlier local builds included in this release

- **Initial screening** — employer board discovery, pay and sponsorship filters, keyword matching, optional local model scoring and a spreadsheet workflow.
- **Incremental screening** — SQLite history, cached evaluations, saved rejections, possible repost flags, additional sources, partial leads and an n8n tracker adapter.

### Validation

[Python, Docker and browser checks](https://github.com/R13NICK/AI-Job-Search-Agent/actions/runs/52709636851) and [container integration and n8n import checks](https://github.com/R13NICK/AI-Job-Search-Agent/actions/runs/52709636887) passed. Live feeds, model quality and authenticated spreadsheet writes remain open checks.
