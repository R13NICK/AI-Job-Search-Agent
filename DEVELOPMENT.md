# How the job tracker became a local application hub

The first workflow could collect a job twice. The dashboard could remember an application only in the browser where it was recorded. Bringing those tools together raised a practical question: when a job turns up again tomorrow, what should change and what must survive?

The current design separates three decisions. A listing can change, its fit score can be reused or recomputed, and the applicant's own status and notes must survive either outcome.

## Build history

This is a retrospective of the prototypes and local builds that led to the [first public release candidate](https://github.com/R13NICK/AI-Job-Search-Agent/releases/tag/v0.3.0-rc.1). The local milestones below predate publication. The public repository starts with the combined implementation.

| Stage | What we learned | What changed |
| --- | --- | --- |
| Spreadsheet prototype | An n8n workflow split search titles, fetched listings in a loop and wrote results to a sheet. Overlapping searches returned the same links. HTTP 429 responses interrupted collection. | A wait step paced requests. Matching on Job URL let the sheet update an existing row. The original scraper remains outside this repository. |
| Separate dashboard | The tracker supported saved, submitted and closed applications. Browser storage tied those decisions to a single browser profile. A provider quota also cut one discovery run short. | We kept the three stages and moved the new board's records to SQLite. Public board APIs and existing tracker rows became independent inputs. |
| Screening prototype | A useful shortlist needed to distinguish a low salary from missing pay and an explicit refusal from uncertain sponsorship. | The first Python build added filters, keyword matching, optional local scoring and a CSV export. Its seven tests passed when rerun from the local snapshot. |
| Incremental screening | A URL check inside one run could not remember a prior rejection or avoid rescoring the next day. Some alerts contained only a title and a link. | Persistent history, score caching, a review queue and a tracker adapter brought the local suite to 18 passing tests. |
| Integrated application board | Rescanning could overwrite decisions if the scorer and the user edited the same fields. | The board updates listing details separately from notes and stage. The integrated snapshot passed 21 tests, including a server restart. |

The test counts come from rerunning each snapshot's own suite in an isolated directory. They describe engineering coverage. They do not measure adoption, actual time saved or model accuracy.

## Problems, changes and regression checks

| Problem | Implemented behavior | Where to verify it |
| --- | --- | --- |
| A tracking parameter makes one vacancy look like two | Normalize supported tracking parameters while retaining job identifiers. A different URL with the same company, title and location is flagged as a possible repost for review. | [URL tests](test_agent.py) · [Repeat and repost tests](test_pipeline.py) |
| Yesterday's score can go stale | The cache includes the CV, job title and text, skills, model settings and weights. A changed job description or CV causes a new evaluation. | [Cache implementation](history.py) · `test_repeat_update_repost` |
| A large batch can exhaust the local model budget | Cap uncached model calls per request. Deferred jobs can be processed if supplied again. A two-job test with a one-call limit exercises three passes. | [Pipeline tests](test_pipeline.py) · `test_budget` |
| An alert without a job description could receive a misleading score | Keep partial listings as unscored leads. A later partial record cannot overwrite an already scored board entry. | [Pipeline tests](test_pipeline.py) · `test_missing_jd` and [board tests](test_board.py) |
| A model can cite experience missing from the CV | In weighted mode, an unsupported quote earns zero for that category. A matching phrase still needs human interpretation. | [Scoring](coaching.py) · `test_evidence` uses a simulated model response |
| An API can ask clients to slow down | Retry transient failures up to twice. Respect short numeric Retry-After delays and stop the current attempt for longer or unsupported delays. | [Source handling](sources.py) · `test_retry` simulates HTTP 429 |
| A refresh or restart could lose a submitted application | Update the payload on rescan while preserving the stage and note. Keep the demo and live databases separate. | [Persistence tests](test_board.py) · [Browser check](checks/browser.py) |

## Reproduce the repeat-search check

From a fresh checkout with Python 3.12 and port 8765 free, run the following commands. For an existing installation, use a separate clean checkout to keep your data intact.

```sh
python -m unittest -v
python agent.py demo
python agent.py demo
```

The [five fictional inputs](example/jobs.json) contain a duplicate tracking link, one below-budget role and one explicit sponsorship refusal. The two remaining jobs are a shortlist and a pay-verification case.

| Observed counter | Clean run | Immediate repeat |
| --- | ---: | ---: |
| Listings received | 5 | 5 |
| Duplicate links | 1 | 1 |
| New unique jobs | 4 | 0 |
| Unchanged unique jobs | 0 | 4 |
| Scores computed | 2 | 0 |
| Scores reused | 0 | 2 |
| Results returned | 2 | 2 |
| Model calls | 0 | 0 |

The demo uses keyword scoring. Both runs made zero model calls. The repeat demonstrates cache reuse. It cannot establish a monetary saving.

## RC2 regression review

[Issue #1](https://github.com/R13NICK/AI-Job-Search-Agent/issues/1) tracks six internal reproductions. The six original tests failed against RC1. After the first fixes, a second pass covered additional conditional offers, unrelated sponsorship, clause order, optional skills and state transitions. The suite now contains 32 tests including 11 [regression tests](test_regressions.py).

| Case | Check |
| --- | --- |
| Partial duplicate | Reverse the two input rows and retain one complete result. |
| Sponsorship | Separate relocation terms from a visa offer. Treat restricted offers as uncertain. |
| Experience | Treat zero as stated. Preserve missing values and exact threshold matches. |
| Base pay | Do not substitute total compensation. Check both the pay field and the description. |
| Mandatory qualifications | Divert missing evidence to review before keyword or model scoring. |
| Board reconciliation | Rescan a changed salary, preserve user edits and restore the record if eligibility returns. |

Reproduce these checks with `python -m unittest -v test_regressions`. The samples are fictional. No external user reports or adoption figures are implied.

## RC1 verification and open work

- [Python, Docker and Chromium run](https://github.com/R13NICK/AI-Job-Search-Agent/actions/runs/52709636851) — the suite ran against a clean checkout. The browser check exercised search, CSV export, status changes, a restart and mobile-width overflow.
- [Container integration run](https://github.com/R13NICK/AI-Job-Search-Agent/actions/runs/52709636887) — the screening endpoint processed the fictional rows twice. A separate dashboard container read both scores from shared SQLite storage. An isolated n8n 3.7.6 container imported and exported both workflows, which remained inactive.

Still to validate on real deployments:

1. Check provider coverage, missing dates and changed listing formats against employer postings.
2. Run a batch through a disposable Google Sheet twice and check that existing notes survive and each URL has one row.
3. Compare local model scores with human assessments of the same roles. Track false exclusions separately from false matches.
4. Review ambiguous duplicate cases when two complete records disagree on compensation or work eligibility.
5. Verify stale or closed listings before applying. A missing result in a later scan does not automatically close the application.

To report a reproducible case, follow [the contribution guide](CONTRIBUTING.md). Include a fictional input, expected behavior, observed behavior and the version tested. Keep CVs, account information and real exports private.
