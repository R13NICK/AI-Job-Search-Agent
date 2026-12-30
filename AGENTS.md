# Codex project instructions

Run from the repository root using Python 3.12. Run python -m unittest -v and python agent.py demo twice. Confirm cache hits on the second run. Tests use synthetic data. Keep all fixtures fictional.
Never commit private data, raw emails, real CVs, profiles, credentials, sheet IDs, workflow exports from an account, logs or database files. Do not read private data without a task requiring it. Keep the Docker context allowlisted. Do not publish, apply to jobs or activate automations without approval.

Architecture
- agent.py handles filtering, CSV and the internal HTTP API. sources.py handles public feeds, Lever and alert imports. history.py stores local SQLite data. coaching.py handles tracker fields and local evidence scoring.
- Preserve /run and /screen contracts. Do not change existing production workflows. Test changes on a copy with anonymized sample rows.
- No paid scraper or hosted AI dependency. Avoid fetching arbitrary links found in mail. Keep partial data separate from scored jobs.
- Repeat Docker and n8n import checks on each release. Live validation still requires a disposable sheet and real provider responses. Validate regional compensation and sponsorship with a human. Never infer eligibility from a keyword score.

## Release review

1. Assess user impact, evidence, privacy, costs and success criteria. Record genuine problems with fictional reproductions.
2. Reproduce each defect before changing the implementation. Add regression coverage and make the smallest compatible fix.
3. Run unit, integration and browser checks. Challenge assumptions with alternate wording, conflicting inputs, repeated runs and missing data.
4. Review the diff separately from the implementation pass. Seek independent human review where possible. Distinguish self-review from external approval.
5. Resolve failures and repeat regression checks. Document limitations, compatibility and test evidence.
6. Publish approved changes only after checking for private files. Verify hosted checks on the exact revision before tagging. Link the evidence back to the issue.
