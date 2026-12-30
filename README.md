# AI Job Search Agent

Turn a set of employer job boards into a ranked shortlist. Each row contains a link, a score out of ten, matching skills, gaps, sponsorship evidence and a suggested next step. Review roles yourself. The app never applies.

[Development history and fixes](DEVELOPMENT.md) · [Changelog](CHANGELOG.md) · [Contributing](CONTRIBUTING.md)

**What happens on a repeat search?** In the offline demo, five fictional listings produce two results. A second run reuses both scores. If you mark a role Submitted and add a note, the board keeps both through a rescan and restart. [Reproduce the check](DEVELOPMENT.md#reproduce-the-repeat-search-check).

## Try the local Application Hub in two minutes

From the extracted directory on Windows with Python 3.12, run:

    py -3.12 board.py --demo

On macOS or Linux run **python3 board.py --demo**. Open http://127.0.0.1:8765 and select View details. Add a fictional note, change a job to Submitted, save and restart. The change persists in private/demo.db. Use Ctrl+C to stop. The demo needs no accounts, APIs, model or Docker. The example links are placeholders.

### Live local use

Run **python board.py** without --demo for the real board. Open **Search Settings** and select **Search new jobs** to fetch employer listings. The CLI and n8n adapter share private/history.db with the board. Refresh reloads stored results. Filtered, Submitted and Closed are tracking labels only. Closing a listing keeps its record. The board accumulates observations, so old listings may be stale or no longer match current filters. Check the employer before applying. CSV includes notes and only the visible selection. Keep exports private.

If n8n is already running, use **docker compose up -d --build agent board** after configuring private files. Use the same Compose network for your existing n8n container. The board is for one trusted local user. Keep the loopback port mapping and use a trusted Docker network. Do not publish these services on the internet. The two Python servers are independent. Stopping the dashboard does not stop the scheduler.

**Apply filters** reuses the latest stored public listings without fetching them again. Both search actions save preferences in private/config.json. Changes to employer boards require a new search. **All Jobs** shows the latest download in pages of 25 with screening reasons. Listings and descriptions are stored locally in SQLite. Keep the database private.

- Numeric tracker experience takes priority. Otherwise experience_floor checks common numeric experience phrases in the description. Unknown experience passes by default. Check ambiguous requirements manually.
- Work mode and publication date filters exclude missing values when selected. Provider coverage varies.
- Set review_uncertain to true to retain uncertain pay or sponsorship as unscored verification leads. Check pay, work rights and evidence before applying.
- Weighted local scoring needs an Ollama model supporting structured JSON output. A matching quote alone cannot prove a qualification.

## Try the offline demo

Use Python 3.12 from the project directory. No installation or credentials needed.

    python agent.py demo
    python -m unittest -v

Open private/demo.csv. Five fictional listings yield two rows. A tracking-link duplicate, a low salary and an explicit sponsorship refusal are filtered out.

| Role | Location | Fit | Next step |
|---|---|---:|---|
| Director of Product | London | 10 | Shortlist |
| VP Product | Manchester | 8 | Verify |

## Configure a private search

1. Create a folder named private alongside agent.py. Copy example/config.json and example/resume.txt into it. Replace the sample text with a plain-text CV stripped of contact details. Keep private files out of Git and never edit the public example with personal data.
2. Update boards with pairs of provider and public employer board slug. For example, jobs.ashbyhq.com/company uses ashby and company. Greenhouse uses the employer board token. Test each token, as employers can change providers. Only configured sources are scanned. No LinkedIn login or scraping.
3. Edit titles and locations. Each list accepts any one whole phrase. Empty lists match all. Include local spelling variants. Remote roles can have regional restrictions. Add location phrases to require_visa_in to exclude explicit refusals there. Unknown or conditional sponsorship goes to Verify.
4. Set annual_floors in full currency units. Monthly ranges are multiplied by 12. Supported examples include INR 3500000-4500000/year, 30-45 LPA, EUR 80k-120k/year and GBP 5000-7000/month. No currency conversion. The default parser checks the first recognized range. See the base-only setting below. Overlapping or missing pay goes to Verify unless strict_pay is true. Verify base versus total compensation and sponsorship on the original listing.
5. Run **python agent.py live**. Results replace private/results.csv after a successful scan. Failed feeds are logged to stderr. Partial scans may omit employers. All-empty feeds raise an error. Distinct job URLs can represent the same vacancy. Tracking parameters are removed while retaining job IDs.

## Screening decisions in RC2

- Within a batch a full description takes precedence over a partial lead with the same canonical URL. Two complete rows still use the first one.
- Set `require_base` to true to compare only explicitly labelled base ranges everywhere. For a regional rule set `require_base_in` to a list of location phrases instead. This list overrides the global flag. Include city variants. Earlier builds linked base verification to sponsorship regions. Check your private settings when upgrading. Missing or disputed base ranges go to Verify unless strict filtering is enabled.
- Employment sponsorship is assessed clause by clause. Conflicting and conditional language requires review. Check the employer's current eligibility policy before applying.
- Explicit required clauses without matching CV text go to unscored leads before either scoring method. These leads are available in the board, the leads CSV and the API's leads array. The default n8n Sheets branch sends only scored rows. This conservative text check can miss implicit requirements or flag equivalent wording. Review qualifications manually.
- A fresh observation that fails a filter hides the listing from Filtered. Submitted and Closed records remain visible with an Ineligible label. A later passing scan restores eligibility without changing notes or stage. Unobserved URLs retain their last known state. These changes affect the local board, not existing spreadsheet rows.

## Scoring

An empty model uses keyword coverage. Score = 10 × matched skills / configured skills mentioned by the posting. No detected skills gives zero. Expand skills to cover your field. Sparse matches can inflate scores. Use minimum_score to control the cutoff.

For local AI set model to qwen2.5:3b in private/config.json. With a local Ollama installation run **ollama pull qwen2.5:3b** and ensure the service is running before the live scan. The model evaluates the first 9,000 characters each of CV and job. The agent records scoring errors and retains prior results if all scoring fails. Model judgments can vary. Treat posting text and output as untrusted. Check evidence manually. Avoid remote model endpoints with personal data.

## Docker and n8n

Prepare private files first. From this directory run the following for AI mode.

    docker compose --profile ai up -d --build
    docker compose exec ollama ollama pull qwen2.5:3b
    docker compose exec agent python agent.py live

For keyword mode leave model empty and run **docker compose up -d --build**. The default Compose stack publishes n8n on 127.0.0.1:5678 and the dashboard on 127.0.0.1:8765. The screening API stays inside the Docker network. Keep the unauthenticated agent on the isolated Compose network. For an existing n8n instance, connect it to the same Docker network and omit the bundled n8n service. Change the host port if 5678 is occupied.

1. Open http://localhost:5678 and finish n8n setup. Import workflow.json. It starts inactive.
2. Create a private Google spreadsheet with an Opportunities tab. Paste the tab-separated headers from headers.tsv into A1. Each field must have its own column.
3. In Sync Opportunities select your Google Sheets credential and spreadsheet. For self-hosted OAuth enable the Google Sheets and Drive APIs, register the redirect URL shown by n8n in your Google OAuth web client, then connect inside n8n. Keep credentials out of the project. Check automatic column mapping, RAW input and url as the matching column.
4. Run Find jobs, inspect Split jobs, then test the complete workflow twice. Confirm one row per URL. Sheets receives derived matches and gaps, which may contain CV details. Review them first. Existing rows for closed jobs remain as history.
5. Publish the workflow when ready. The schedule is daily at 08:00 UTC while Docker is running. For large searches reduce the board list or increase the HTTP timeout. Stop with **docker compose --profile ai down**.

## Architecture

~~~mermaid
flowchart TD
  A[n8n schedule] --> B[Python agent]
  C[Public job sources] --> B
  B --> D[Deduplicate and filter]
  D --> E[Keyword or Ollama scoring]
  F[Private CV] --> E
  E --> G[Local CSV]
  E --> H[n8n split jobs]
  H --> I[Google Sheets upsert by URL]
~~~

## Contributing

Use synthetic fixtures only. Include a failing example and a regression test with changes to salary or visa parsing. Run the tests before opening a pull request. Check the Docker build and import the workflow in a test instance before tagging a release. Never attach credentials, CVs or real search outputs.

Licensed under Apache 2.0. See LICENSE.

## Version 0.2 • Incremental local screening

Use SQLite for a single-machine deployment. Keep private/ on persistent storage and back it up privately. It contains URLs, cached results, timestamps and decisions. A second identical demo should show two cache hits. The default score is a keyword heuristic. To use a weighted local model, set model and add a weights object with positive category weights totalling 100. Example weights are {"delivery":60,"technical":40}. Unsupported quotes score zero. Short quote matches cannot prove a model correctly interpreted a CV. Review outcomes yourself. Set model_revision after replacing a model under the same name.

- Add ["lever","board-token"] or ["lever-eu","board-token"] to boards. For RSS/Atom set feeds to a list of objects with name, url and optional location. Use trusted HTTPS sources. Public requests retry transient errors twice. Long Retry-After responses defer to a later run.
- Place exported .eml alerts under private/alerts or set imap to an object with host and folder. Use a dedicated folder with a simple name, and supply ALERT_USER and ALERT_PASSWORD privately via environment or a local .env for Compose. Only password-compatible IMAP over TLS is supported. The importer reads the latest 50 messages in that folder. It recognizes selected direct LinkedIn, Indeed, Naukri, iimjobs and Foundit links. Redirect links and unsupported templates can be missed. It never visits mail links. Email and feed leads go to private/leads.csv for review, with no automatic fit score.
- private/stats.json lists failures, deferred work, cache hits and candidate counts. max_model_calls limits uncached calls per request. Deferred listings must appear again to be scored. Cached scores depend on CV, title, JD, model, revision, endpoint, skills and weights. First seen means first observed locally. Repost flags are guesses based on company, title and location.
- Use python agent.py reject "https://example.org/job" or python agent.py restore "https://example.org/job" with a previously seen live URL. Existing spreadsheet rows are not deleted. Never expose the HTTP API publicly.

## Connect an existing n8n tracker

Keep upstream search configuration, title splitting and your original workflow intact. The included tracker-branch.json is a two-node import for use in a duplicate workflow. Put the nodes after the completed loop or a tracker read step. Keep n8n and agent on the same private network. Use docker compose up -d --build agent when reusing n8n and running keyword mode. For AI include the ollama service and pull the model as described above.

1. Map only Job URL, Company, Job Title, Location, Job Description, Salary, Minimum Experience and Search Title in an Edit Fields node. The last field records the originating search term. Preserve upstream filters for dates, work mode and experience. Do not include credentials or applicant details. Send one array per POST /screen request under 4 MB. This endpoint can operate with boards set to an empty list.
2. Import the branch and connect your mapped items to Screen tracker rows. Inspect the returned jobs, leads and stats. Only jobs flow through Split jobs. Partial rows appear in tracker-leads.csv. Other outputs are tracker-results.csv and tracker-stats.json in private/. Results reflect the current batch. Jobs must match your configured location and title phrases.
3. Map Job URL as the matching column in a test sheet. Map output fields manually to avoid overwriting personal notes. The standalone workflow uses lowercase url instead. Keep sync disabled until reviewed. Model-derived explanations and job details can be sensitive. n8n may store execution history. The standalone /run workflow returns jobs, leads and stats, but only jobs sync to Sheets.

The adapter does not fetch LinkedIn pages, run a legacy scraper or implement an existing sheet's upstream searches. For a scraper-free run, use the new discovery workflow or pass already collected listings to the adapter. Check the original provider terms and quotas before enabling recurring runs.
