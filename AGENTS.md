# Codex project instructions

Run from the repository root using Python 3.12. Run python -m unittest -v and python agent.py demo twice. Confirm cache hits on the second run. Tests use synthetic data. Keep all fixtures fictional.
Never commit private data, raw emails, real CVs, profiles, credentials, sheet IDs, workflow exports from an account, logs or database files. Do not read private data without a task requiring it. Keep the Docker context allowlisted. Do not publish, apply to jobs or activate automations without approval.

Architecture
- agent.py handles filtering, CSV and the internal HTTP API. sources.py handles public feeds, Lever and alert imports. history.py stores local SQLite data. coaching.py handles tracker fields and local evidence scoring.
- Preserve /run and /screen contracts. Do not change existing production workflows. Test changes on a copy with anonymized sample rows.
- No paid scraper or hosted AI dependency. Avoid fetching arbitrary links found in mail. Keep partial data separate from scored jobs.
- Next validation tasks are Docker build, offline n8n import, testing a sample tracker batch against a disposable sheet and checking live provider responses. Validate regional compensation and sponsorship with a human. Never infer eligibility from a keyword score.
