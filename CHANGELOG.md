# 0.3.0-rc.1

Local application tracking now shares SQLite with the job screening agent. Scored jobs and partial leads appear in one searchable board. Submitted and Closed states and private notes survive repeated scans. The tracker accepts an optional numeric minimum experience field. Existing local databases gain an applications table on first use. Run a fresh search to populate it. Historical exports and browser storage are not imported.

Release checks still required before promoting to stable include browser, Docker, real provider, model and n8n validation.
